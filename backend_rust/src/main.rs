use axum::{
    extract::{Json as AxumJson, State},
    http::{HeaderMap, StatusCode},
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
use hmac::{Hmac, Mac};
use rand::{Rng, RngCore};
use rusqlite::{params, Connection};
use sha2::Sha256;
use uuid::Uuid;

const VERSION: &str = "2.8.0";
const MIN_PASSWORD: usize = 12;
const PBKDF2_ITERATIONS: u32 = 300_000;
const SESSION_HOURS: i64 = 24;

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
    role: Option<String>,
    must_change_password: bool,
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
    init_schema(&conn);
    seed_admin(&conn);

    let state = AppState {
        db: Arc::new(Mutex::new(conn)),
        hosted,
        access_key: access_key.clone(),
        allowed_origins: allowed_origins.clone(),
    };

    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any)
        .expose_headers(Any);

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
        .route("/api/login", post(login))
        .route("/api/logout", post(logout))
        .route("/api/me", get(me))
        .route("/api/change-password", post(change_password))
        .route("/api/users", get(users_list).post(create_user))
        .route("/api/notifications", get(notifications))
        .route("/api/notifications/read", post(notifications_read))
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

async fn bootstrap(State(state): State<AppState>, headers: HeaderMap) -> (StatusCode, Json<BootstrapResponse>) {
    let cloud = state.hosted;
    let access_key_required = state.access_key.is_some();
    let (user, role, must_change_password) = {
        let db = state.db.lock().unwrap();
        match session_user(&db, &headers) {
            Some(s) => {
                let must = must_change(&db, &s.username);
                (s.username, Some(s.role), must)
            }
            None => ("local".to_string(), None, false),
        }
    };

    let body = BootstrapResponse {
        token: Uuid::new_v4().to_string(),
        user,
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
        role,
        must_change_password,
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

fn init_schema(conn: &Connection) {
    let _ = conn.execute_batch(
        "CREATE TABLE IF NOT EXISTS workflows(name TEXT PRIMARY KEY, config TEXT NOT NULL);
         CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, created TEXT, owner TEXT, status TEXT, detail TEXT);
         CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, run TEXT);
         CREATE TABLE IF NOT EXISTS schedules(name TEXT PRIMARY KEY, at TEXT, enabled INTEGER, last TEXT, owner TEXT);
         CREATE TABLE IF NOT EXISTS prompt_library(owner TEXT, kind TEXT, name TEXT, data TEXT, PRIMARY KEY(owner,kind,name));
         CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'member', must_change INTEGER NOT NULL DEFAULT 0, created TEXT, updated TEXT);
         CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, username TEXT NOT NULL, created TEXT, expires TEXT);
         CREATE TABLE IF NOT EXISTS notifications(id TEXT PRIMARY KEY, recipient TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT, read INTEGER NOT NULL DEFAULT 0, created TEXT);"
    );
}

fn now() -> String { chrono::Utc::now().to_rfc3339() }

fn err(status: StatusCode, message: &str) -> (StatusCode, Json<serde_json::Value>) {
    (status, Json(serde_json::json!({ "error": message })))
}

fn pbkdf2_sha256(password: &str, salt: &[u8], iterations: u32) -> [u8; 32] {
    let prf = |data: &[u8]| -> [u8; 32] {
        let mut mac = Hmac::<Sha256>::new_from_slice(password.as_bytes()).expect("HMAC accepts any key length");
        mac.update(data);
        let bytes = mac.finalize().into_bytes();
        let mut out = [0u8; 32];
        out.copy_from_slice(&bytes);
        out
    };
    let mut block = prf(&[salt, &1u32.to_be_bytes()].concat());
    let mut result = block;
    for _ in 1..iterations {
        block = prf(&block);
        for (r, b) in result.iter_mut().zip(block.iter()) { *r ^= b; }
    }
    result
}

fn hash_password(password: &str) -> (String, String) {
    let mut salt = [0u8; 16];
    rand::thread_rng().fill_bytes(&mut salt);
    (hex::encode(salt), hex::encode(pbkdf2_sha256(password, &salt, PBKDF2_ITERATIONS)))
}

fn verify_password(password: &str, salt_hex: &str, hash_hex: &str) -> bool {
    let salt = hex::decode(salt_hex).unwrap_or_default();
    let expected = hex::decode(hash_hex).unwrap_or_default();
    ct_eq(&pbkdf2_sha256(password, &salt, PBKDF2_ITERATIONS), &expected)
}

fn ct_eq(a: &[u8], b: &[u8]) -> bool {
    a.len() == b.len() && a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

fn role_rank(role: &str) -> u8 {
    match role { "master_admin" => 2, "admin" => 1, _ => 0 }
}

fn valid_password(password: &str) -> bool { password.len() >= MIN_PASSWORD }

fn valid_username(username: &str) -> bool {
    !username.is_empty() && username.len() <= 64 && username.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'))
}

fn random_password(length: usize) -> String {
    const ALPHABET: &[u8] = b"ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789";
    let mut rng = rand::thread_rng();
    (0..length).map(|_| ALPHABET[rng.gen_range(0..ALPHABET.len())] as char).collect()
}

struct Session { token: String, username: String, role: String }

fn session_user(db: &Connection, headers: &HeaderMap) -> Option<Session> {
    let token = headers.get("authorization").and_then(|v| v.to_str().ok()).and_then(|v| v.strip_prefix("Bearer ")).map(str::trim)
        .or_else(|| headers.get("x-studio-session").and_then(|v| v.to_str().ok()))
        .filter(|t| !t.is_empty())?.to_string();
    db.query_row(
        "SELECT u.username, u.role FROM sessions s JOIN users u ON u.username = s.username WHERE s.token = ?1 AND s.expires > ?2",
        params![token, now()],
        |r| Ok(Session { token: token.clone(), username: r.get(0)?, role: r.get(1)? }),
    ).ok()
}

fn must_change(db: &Connection, username: &str) -> bool {
    db.query_row("SELECT must_change FROM users WHERE username = ?1", [username], |r| r.get::<_, i64>(0)).map(|v| v != 0).unwrap_or(false)
}

fn seed_admin(conn: &Connection) {
    let count = conn.query_row("SELECT COUNT(*) FROM users", [], |r| r.get::<_, i64>(0)).unwrap_or(0);
    if count > 0 { return }
    let from_env = std::env::var("EAS_ADMIN_PASSWORD").ok().filter(|p| valid_password(p));
    let password = from_env.clone().unwrap_or_else(|| random_password(16));
    let (salt, hash) = hash_password(&password);
    let _ = conn.execute(
        "INSERT INTO users(username, salt, hash, role, must_change, created, updated) VALUES('admin', ?1, ?2, 'master_admin', 1, ?3, ?3)",
        params![salt, hash, now()],
    );
    if from_env.is_none() {
        println!("Initial master admin: admin / {} (change it after first sign-in)", password);
    }
}

fn notify_password_change(db: &Connection, target: &str, actor: &str) {
    let mut recipients = vec![target.to_string()];
    if let Ok(mut stmt) = db.prepare("SELECT username FROM users WHERE role IN ('admin', 'master_admin')") {
        if let Ok(rows) = stmt.query_map([], |r| r.get::<_, String>(0)) {
            recipients.extend(rows.flatten());
        }
    }
    recipients.sort();
    recipients.dedup();
    let title = format!("Password changed for {}", target);
    let body = if target == actor {
        format!("The password was changed by {}. If this was not you, contact a master admin.", actor)
    } else {
        format!("The password was reset by {}. Set a new one at your next sign-in.", actor)
    };
    for recipient in recipients {
        let _ = db.execute(
            "INSERT INTO notifications(id, recipient, kind, title, body, read, created) VALUES(?1, ?2, 'password', ?3, ?4, 0, ?5)",
            params![Uuid::new_v4().to_string(), recipient, title, body, now()],
        );
    }
}

async fn login(State(state): State<AppState>, AxumJson(body): AxumJson<serde_json::Value>) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let username = body["username"].as_str().unwrap_or("").trim();
    let password = body["password"].as_str().unwrap_or("");
    let row: Result<(String, String, String, i64), _> = db.query_row(
        "SELECT salt, hash, role, must_change FROM users WHERE username = ?1",
        [username], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)),
    );
    let (salt, hash, role, must_change_flag) = match row {
        Ok(v) => v,
        Err(_) => {
            pbkdf2_sha256(password, b"dummy-salt", PBKDF2_ITERATIONS);
            return err(StatusCode::UNAUTHORIZED, "Wrong username or password");
        }
    };
    if !verify_password(password, &salt, &hash) { return err(StatusCode::UNAUTHORIZED, "Wrong username or password") }
    let token = Uuid::new_v4().to_string();
    let created = now();
    let expires = (chrono::Utc::now() + chrono::Duration::hours(SESSION_HOURS)).to_rfc3339();
    let _ = db.execute("DELETE FROM sessions WHERE expires < ?1", [&created]);
    let _ = db.execute("INSERT INTO sessions(token, username, created, expires) VALUES(?1, ?2, ?3, ?4)", params![token, username, created, expires]);
    json_response(serde_json::json!({ "token": token, "username": username, "role": role, "must_change_password": must_change_flag != 0 }))
}

async fn logout(State(state): State<AppState>, headers: HeaderMap) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    let _ = db.execute("DELETE FROM sessions WHERE token = ?1", [&session.token]);
    json_response(serde_json::json!({ "status": "signed out" }))
}

async fn me(State(state): State<AppState>, headers: HeaderMap) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    json_response(serde_json::json!({ "username": session.username, "role": session.role, "must_change_password": must_change(&db, &session.username) }))
}

async fn change_password(State(state): State<AppState>, headers: HeaderMap, AxumJson(body): AxumJson<serde_json::Value>) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    let target = body["username"].as_str().unwrap_or(&session.username).to_string();
    let new_password = body["new_password"].as_str().unwrap_or("");
    if !valid_password(new_password) { return err(StatusCode::BAD_REQUEST, &format!("New password must be at least {} characters", MIN_PASSWORD)) }
    let row: Result<(String, String, String), _> = db.query_row("SELECT salt, hash, role FROM users WHERE username = ?1", [&target], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)));
    let (salt, hash, target_role) = match row { Ok(v) => v, Err(_) => return err(StatusCode::NOT_FOUND, "User not found") };
    if target == session.username {
        if !verify_password(body["old_password"].as_str().unwrap_or(""), &salt, &hash) { return err(StatusCode::FORBIDDEN, "Current password is not correct") }
    } else if role_rank(&session.role) <= role_rank(&target_role) {
        return err(StatusCode::FORBIDDEN, "You can only reset passwords for users below your role");
    }
    let (new_salt, new_hash) = hash_password(new_password);
    let must = i64::from(target != session.username);
    let _ = db.execute("UPDATE users SET salt = ?1, hash = ?2, must_change = ?3, updated = ?4 WHERE username = ?5", params![new_salt, new_hash, must, now(), target]);
    let _ = db.execute("DELETE FROM sessions WHERE username = ?1 AND token <> ?2", params![target, session.token]);
    notify_password_change(&db, &target, &session.username);
    json_response(serde_json::json!({ "status": "changed", "username": target }))
}

async fn users_list(State(state): State<AppState>, headers: HeaderMap) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    if role_rank(&session.role) < 1 { return err(StatusCode::FORBIDDEN, "Admins only") }
    let mut out = vec![];
    if let Ok(mut stmt) = db.prepare("SELECT username, role, must_change, created FROM users ORDER BY username") {
        if let Ok(rows) = stmt.query_map([], |r| Ok(serde_json::json!({
            "username": r.get::<_, String>(0)?,
            "role": r.get::<_, String>(1)?,
            "must_change_password": r.get::<_, i64>(2)? != 0,
            "created": r.get::<_, Option<String>>(3)?,
        }))) {
            out.extend(rows.flatten());
        }
    }
    json_response(serde_json::json!({ "users": out }))
}

async fn create_user(State(state): State<AppState>, headers: HeaderMap, AxumJson(body): AxumJson<serde_json::Value>) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    if role_rank(&session.role) < 1 { return err(StatusCode::FORBIDDEN, "Admins only") }
    let username = body["username"].as_str().unwrap_or("").trim().to_string();
    if !valid_username(&username) { return err(StatusCode::BAD_REQUEST, "Username must be 1-64 letters, digits, dot, dash or underscore") }
    let role = body["role"].as_str().unwrap_or("member");
    if !["member", "admin", "master_admin"].contains(&role) { return err(StatusCode::BAD_REQUEST, "Unknown role") }
    if session.role != "master_admin" && role != "member" { return err(StatusCode::FORBIDDEN, "Only a master admin can create admin users") }
    let password = body["password"].as_str().filter(|p| !p.is_empty()).map(str::to_string).unwrap_or_else(|| random_password(16));
    if !valid_password(&password) { return err(StatusCode::BAD_REQUEST, &format!("Password must be at least {} characters", MIN_PASSWORD)) }
    let (salt, hash) = hash_password(&password);
    match db.execute(
        "INSERT INTO users(username, salt, hash, role, must_change, created, updated) VALUES(?1, ?2, ?3, ?4, 1, ?5, ?5)",
        params![username, salt, hash, role, now()],
    ) {
        Ok(_) => json_response(serde_json::json!({ "username": username, "role": role, "temporary_password": password })),
        Err(_) => err(StatusCode::CONFLICT, "User already exists"),
    }
}

async fn notifications(State(state): State<AppState>, headers: HeaderMap) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    let mut out = vec![];
    if let Ok(mut stmt) = db.prepare("SELECT id, kind, title, body, read, created FROM notifications WHERE recipient = ?1 ORDER BY created DESC LIMIT 50") {
        if let Ok(rows) = stmt.query_map([&session.username], |r| Ok(serde_json::json!({
            "id": r.get::<_, String>(0)?,
            "kind": r.get::<_, String>(1)?,
            "title": r.get::<_, String>(2)?,
            "body": r.get::<_, Option<String>>(3)?,
            "read": r.get::<_, i64>(4)? != 0,
            "created": r.get::<_, Option<String>>(5)?,
        }))) {
            out.extend(rows.flatten());
        }
    }
    let unread = out.iter().filter(|n| n["read"] == false).count();
    json_response(serde_json::json!({ "notifications": out, "unread": unread }))
}

async fn notifications_read(State(state): State<AppState>, headers: HeaderMap, AxumJson(body): AxumJson<serde_json::Value>) -> (StatusCode, Json<serde_json::Value>) {
    let db = state.db.lock().unwrap();
    let Some(session) = session_user(&db, &headers) else { return err(StatusCode::UNAUTHORIZED, "Sign in first") };
    let changed = match body["ids"].as_array() {
        Some(ids) => ids.iter().filter_map(|id| id.as_str())
            .filter_map(|id| db.execute("UPDATE notifications SET read = 1 WHERE id = ?1 AND recipient = ?2", params![id, session.username]).ok())
            .sum::<usize>(),
        None => db.execute("UPDATE notifications SET read = 1 WHERE recipient = ?1", [&session.username]).unwrap_or(0),
    };
    json_response(serde_json::json!({ "marked_read": changed }))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_db() -> Connection {
        let conn = Connection::open_in_memory().unwrap();
        init_schema(&conn);
        conn
    }

    #[test]
    fn pbkdf2_matches_known_vectors() {
        assert_eq!(hex::encode(pbkdf2_sha256("password", b"salt", 1)), "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b");
        assert_eq!(hex::encode(pbkdf2_sha256("password", b"salt", 4096)), "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a");
    }

    #[test]
    fn password_hash_roundtrip() {
        let (salt, hash) = hash_password("correct horse battery");
        assert!(verify_password("correct horse battery", &salt, &hash));
        assert!(!verify_password("wrong password", &salt, &hash));
    }

    #[test]
    fn constant_time_compare() {
        assert!(ct_eq(b"abc", b"abc"));
        assert!(!ct_eq(b"abc", b"abd"));
        assert!(!ct_eq(b"abc", b"ab"));
    }

    #[test]
    fn role_ranking() {
        assert!(role_rank("master_admin") > role_rank("admin"));
        assert!(role_rank("admin") > role_rank("member"));
        assert_eq!(role_rank("member"), 0);
    }

    #[test]
    fn password_and_username_policy() {
        assert!(!valid_password("short"));
        assert!(valid_password("twelve chars"));
        assert!(valid_username("ops.team_1"));
        assert!(!valid_username("bad name"));
        assert!(!valid_username(""));
    }

    #[test]
    fn password_change_notifies_admins_and_target() {
        let conn = test_db();
        for (name, role) in [("admin", "master_admin"), ("boss", "admin"), ("worker", "member")] {
            conn.execute(
                "INSERT INTO users(username, salt, hash, role, must_change, created, updated) VALUES(?1, 's', 'h', ?2, 0, 't', 't')",
                params![name, role],
            ).unwrap();
        }
        notify_password_change(&conn, "worker", "admin");
        let mut stmt = conn.prepare("SELECT recipient FROM notifications ORDER BY recipient").unwrap();
        let recipients: Vec<String> = stmt.query_map([], |r| r.get(0)).unwrap().flatten().collect();
        assert_eq!(recipients, vec!["admin", "boss", "worker"]);
    }

    #[test]
    fn admin_seed_is_master_admin_with_temporary_password() {
        let conn = test_db();
        std::env::set_var("EAS_ADMIN_PASSWORD", "a-strong-initial-pass");
        seed_admin(&conn);
        std::env::remove_var("EAS_ADMIN_PASSWORD");
        let (role, must): (String, i64) = conn.query_row(
            "SELECT role, must_change FROM users WHERE username = 'admin'", [], |r| Ok((r.get(0).unwrap(), r.get(1).unwrap())),
        ).unwrap();
        assert_eq!(role, "master_admin");
        assert_eq!(must, 1);
        seed_admin(&conn);
        let count: i64 = conn.query_row("SELECT COUNT(*) FROM users", [], |r| r.get::<_, i64>(0)).unwrap();
        assert_eq!(count, 1);
    }
}