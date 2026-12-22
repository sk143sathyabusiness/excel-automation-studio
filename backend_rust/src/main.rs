use axum::{
    extract::{Json as AxumJson, State},
    http::StatusCode,
    middleware::{self, Next},
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use serde::Serialize;
use std::net::SocketAddr;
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

// Middleware that adds X-Studio-Version header to ALL responses
async fn add_version_header(
    req: axum::http::Request<axum::body::Body>,
    next: Next,
) -> axum::response::Response {
    let mut response = next.run(req).await;
    // Only add if not already present
    if !response.headers().contains_key("X-Studio-Version") {
        let _ = response
            .headers_mut()
            .insert("X-Studio-Version", axum::http::HeaderValue::from_static(VERSION));
    }
    response
}

fn json_response<T: Serialize + Clone>(data: T) -> (StatusCode, Json<T>) {
    (StatusCode::OK, Json(data))
}

fn get_db_path() -> std::path::PathBuf {
    let dir = std::env::var("EAS_DATA_DIR").unwrap_or_else(|_| "workspace".to_string());
    let path = std::path::PathBuf::from("/tmp").join(&dir);
    if let Some(parent) = path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    path
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt::init();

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
    let conn = Connection::open(&db_path)
        .or_else(|_| Connection::open_in_memory())
        .expect("Failed to open database");
    let _ = conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS workflows(name TEXT PRIMARY KEY, config TEXT NOT NULL);
         CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, owner TEXT, status TEXT, detail TEXT);
         CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, run TEXT);
         CREATE TABLE IF NOT EXISTS schedules(name TEXT PRIMARY KEY, at TEXT, enabled INTEGER, last TEXT, owner TEXT);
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
        .layer(middleware::from_fn(add_version_header))
        .layer(cors);

    let port: u16 = std::env::var("PORT")
        .unwrap_or_else(|_| "8781".to_string())
        .parse()
        .unwrap_or(8781);

    let host = std::env::var("EAS_HOST").unwrap_or_else(|_| "0.0.0.0".to_string());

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

async fn healthz() -> (StatusCode, Json<HealthResponse>) {
    json_response(HealthResponse { status: "ok", version: VERSION })
}

async fn bootstrap(State(state): State<AppState>) -> (StatusCode, Json<BootstrapResponse>) {
    let cloud = state.hosted;
    let access_key_required = state.access_key.is_some();

    let body = BootstrapResponse {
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
    };

    json_response(body)
}

// All other handlers return (StatusCode, Json<T>) - same pattern

async fn list_files() -> (StatusCode, Json<Vec<String>>) { json_response(vec![]) }
async fn list_workflows(State(state): State<AppState>) -> (StatusCode, Json<Vec<serde_json::Value>>) {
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
    json_response(result)
}
async fn history() -> (StatusCode, Json<Vec<serde_json::Value>>) { json_response(vec![]) }
async fn schedules() -> (StatusCode, Json<Vec<serde_json::Value>>) { json_response(vec![]) }
async fn prompt_library_get() -> (StatusCode, Json<Vec<serde_json::Value>>) { json_response(vec![]) }
async fn latest() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn discover() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn sheet() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn grid_page() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn grid_values() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn row_page() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn values() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn preview_post() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn compare() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn preview_export() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn revise() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn prompt_library_post() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn approve() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn cancel() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn restore() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn save_workflow(AxumJson(body): AxumJson<serde_json::Value>) -> (StatusCode, Json<serde_json::Value>) {
    json_response(serde_json::json!({ "status": "Not implemented", "received": body }))
}
async fn delete_workflow() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not found" })) }
async fn delete_schedule() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not found" })) }
async fn run_schedule() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn schedule() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }
async fn upload() -> (StatusCode, Json<serde_json::Value>) { json_response(serde_json::json!({ "error": "Not implemented" })) }