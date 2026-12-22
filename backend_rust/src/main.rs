use axum::{
    extract::{Json as AxumJson, State},
    http::StatusCode,
    routing::{get, post},
    Json, Router,
};
use serde::Serialize;
use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use tokio::net::TcpListener;
use tower_http::cors::{Any, CorsLayer};
use rusqlite::Connection;
use uuid::Uuid;

const VERSION: &str = "2.8.0";

#[derive(Serialize, Clone)]
struct HealthResponse {
    status: &'static str,
    version: &'static str,
}

#[derive(Serialize, Clone)]
struct BootstrapResponse {
    token: String,
    user: String,
    files: Vec<String>,
    lan: bool,
    cloud: bool,
    access_key_required: bool,
    mode: String,
    windows: bool,
    root: String,
    version: String,
    legacy_com_read: bool,
    read_mode: String,
}

#[derive(Clone)]
struct AppState {
    db: Arc<Mutex<Connection>>,
    hosted: bool,
    access_key: Option<String>,
    allowed_origins: Vec<String>,
}

fn get_db_path() -> PathBuf {
    // Use /tmp as fallback for Render compatibility
    let dir = std::env::var("EAS_DATA_DIR").unwrap_or_else(|_ | "workspace".to_string());
    let path = if dir.starts_with('/') {
        PathBuf::from(&dir)
    } else {
        // Relative path: use /tmp as base for Render
        std::path::PathBuf::from("/tmp").join(&dir)
    };
    // Ensure parent directory exists
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    path
}

#[tokio::main]
async fn main() {
    // Initialize logging
    tracing_subscriber::fmt::init();

    // Environment configuration
    let hosted = std::env::var("EAS_HOSTED").unwrap_or_default().to_lowercase() == "1";
    let allowed_origins: Vec<String> = std::env::var("EAS_ALLOWED_ORIGINS")
        .unwrap_or_default()
        .split(',')
        .map(|s| s.trim().trim_end_matches('/').to_string())
        .filter(|s| !s.is_empty())
        .collect();
    let hosted = hosted || !allowed_origins.is_empty();
    let access_key = std::env::var("EAS_ACCESS_KEY").ok();

    let db_path = get_db_path();

    // Open/create database
    let conn = Connection::open(&db_path)
        .or_else(|_| Connection::open_in_memory())
        .expect("Failed to open database");
    let _ = conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS workflows(name TEXT PRIMARY KEY, config TEXT NOT NULL);\n\
         CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, owner TEXT, status TEXT, detail TEXT);\n\
         CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, run TEXT);\n\
         CREATE TABLE IF NOT EXISTS schedules(name TEXT PRIMARY KEY, at TEXT, enabled INTEGER, last TEXT, owner TEXT);\n\
         CREATE TABLE IF NOT EXISTS prompt_library(owner TEXT, kind TEXT, name TEXT, data TEXT, PRIMARY KEY(owner,kind,name));"
    );

    let state = AppState {
        db: Arc::new(Mutex::new(conn)),
        hosted,
        access_key: access_key.clone(),
        allowed_origins: allowed_origins.clone(),
    };

    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any);

    let app = Router::new()
        .route("/healthz", get(healthz))
        .route("/api/bootstrap", get(bootstrap))
        .route("/api/files", get(list_files))
        .route("/api/workflows", get(list_workflows))
        .route("/api/history", get(history))
        .route("/api/schedules", get(schedules))
        .route("/api/prompt-library", get(prompt_library_get))
        .route("/api/latest", post(latest))
        .route("/api/discover", post(discover))
        .route("/api/sheet", post(sheet))
        .route("/api/grid-page", post(grid_page))
        .route("/api/grid-values", post(grid_values))
        .route("/api/row-page", post(row_page))
        .route("/api/values", post(values))
        .route("/api/preview", post(preview_post))
        .route("/api/compare", post(compare))
        .route("/api/preview-export", post(preview_export))
        .route("/api/revise", post(revise))
        .route("/api/prompt-library", post(prompt_library_post))
        .route("/api/approve", post(approve))
        .route("/api/cancel", post(cancel))
        .route("/api/restore", post(restore))
        .route("/api/save-workflow", post(save_workflow))
        .route("/api/delete-workflow", post(delete_workflow))
        .route("/api/delete-schedule", post(delete_schedule))
        .route("/api/run-schedule", post(run_schedule))
        .route("/api/schedule", post(schedule))
        .route("/api/upload", post(upload))
        .with_state(state)
        .layer(cors);

    let port: u16 = std::env::var("PORT")
        .unwrap_or_else(|_| "8781".to_string())
        .parse()
        .unwrap_or(8781);

    let host = std::env::var("EAS_HOST")
        .unwrap_or_else(|_| "0.0.0.0".to_string());

    let addr: SocketAddr = format!("{}:{}", host, port).parse().unwrap();
    println!("Excel Automation Studio V{}: http://{} | backend: rust", VERSION, addr);
    if hosted {
        println!("Cloud mode: allowed origins: {:?}", allowed_origins);
        if access_key.is_none() {
            println!("Access key: none (open access)");
        }
    }

    let listener = TcpListener::bind(addr).await.unwrap();
    axum::serve(listener, app).await.unwrap();
}

async fn healthz() -> Json<HealthResponse> {
    Json(HealthResponse { status: "ok", version: VERSION })
}

async fn bootstrap(State(state): State<AppState>) -> Json<BootstrapResponse> {
    let cloud = state.hosted;
    let access_key_required = state.access_key.is_some();

    Json(BootstrapResponse {
        token: Uuid::new_v4().to_string(),
        user: "local".to_string(),
        files: vec![],
        lan: false,
        cloud,
        access_key_required,
        mode: if cloud { "cloud" } else { "local" }.to_string(),
        windows: cfg!(target_os = "windows"),
        root: std::env::current_dir().unwrap_or_default().to_string_lossy().to_string(),
        version: VERSION.to_string(),
        legacy_com_read: false,
        read_mode: "portable-first, no automatic COM fallback".to_string(),
    })
}

async fn list_files() -> Json<Vec<String>> { Json(vec![]) }
async fn list_workflows(State(state): State<AppState>) -> Json<Vec<serde_json::Value>> {
    let db = state.db.lock().unwrap();
    let mut stmt = db.prepare("SELECT name, config FROM workflows ORDER BY name").unwrap();
    let rows = stmt.query_map([], |row| {
        Ok(serde_json::json!({
            "name": row.get::<_, String>(0).unwrap(),
            "config": serde_json::from_str::<serde_json::Value>(&row.get::<_, String>(1).unwrap()).unwrap_or_default()
        }))
    }).unwrap();
    let mut result = vec![];
    for row in rows {
        result.push(row.unwrap());
    }
    Json(result)
}
async fn history() -> Json<Vec<serde_json::Value>> { Json(vec![]) }
async fn schedules() -> Json<Vec<serde_json::Value>> { Json(vec![]) }
async fn prompt_library_get() -> Json<Vec<serde_json::Value>> { Json(vec![]) }
async fn latest() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn discover() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn sheet() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn grid_page() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn grid_values() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn row_page() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn values() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn preview_post() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn compare() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn preview_export() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn revise() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn prompt_library_post() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn approve() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn cancel() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn restore() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn save_workflow(AxumJson(body): AxumJson<serde_json::Value>) -> Json<serde_json::Value> {
    Json(serde_json::json!({ "status": "Not implemented", "received": body }))
}
async fn delete_workflow() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn delete_schedule() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn run_schedule() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn schedule() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }
async fn upload() -> Json<serde_json::Value> { Json(serde_json::json!({ "error": "Not implemented" })) }