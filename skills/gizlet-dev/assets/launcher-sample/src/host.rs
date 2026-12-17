//! A client of Gizlet OS's host proxy: the Unix socket named in `GIZLET_HOST_SOCK` when the
//! profile granted the app a permission, or runs it as its home launcher.
//!
//! The protocol is JSON lines. The proxy says `{"type":"hello",...}` first; each request
//! `{"id":N,"method":"...","params":{...}}` is answered `{"id":N,"ok":true,"result":{...}}` or
//! `{"id":N,"ok":false,"error":{"code":"...","message":"..."}}`; events come as
//! `{"type":"event","event":"...","data":{...}}`.

use serde_json::{Value, json};
use std::io::{self, BufRead, BufReader, Lines, Write};
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};

/// Where Gizlet OS names the socket.
pub const ENV: &str = "GIZLET_HOST_SOCK";
/// How long a request may take before the proxy is taken to be gone.
const ANSWER_TIMEOUT: Duration = Duration::from_secs(10);

/// A request refused or failed. `code` is one of the proxy's: `permission_denied`,
/// `kids_mode_blocked`, `invalid_params`, `not_found`, `user_cancelled`, `busy`,
/// `space_exhausted`, `too_large`, `io_error` or `internal`.
#[derive(Clone, Debug, PartialEq)]
pub struct HostError {
    pub code: String,
    pub message: String,
}

impl std::fmt::Display for HostError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{} ({})", self.message, self.code)
    }
}

impl std::error::Error for HostError {}

impl HostError {
    fn gone() -> HostError {
        HostError { code: "io_error".into(), message: "the host proxy went away".into() }
    }
}

enum Message {
    Answer { id: u64, result: Result<Value, HostError> },
    Event { event: String, data: Value },
    Closed,
}

/// An open connection to the proxy.
pub struct Host {
    /// The proxy's greeting: `mode` (`launcher`, `preview` or `app`), `kids_mode`, `capabilities`,
    /// `profile` and, for a launcher, `return_context` (how the app it started last ended).
    pub hello: Value,
    writer: UnixStream,
    next: u64,
    incoming: Receiver<Message>,
    /// Events that arrived while a request waited for its answer.
    pending: Vec<(String, Value)>,
}

impl Host {
    /// Connects to the socket in `GIZLET_HOST_SOCK`, or None when the app runs without one.
    pub fn from_env() -> Option<io::Result<Host>> {
        let path = std::env::var_os(ENV).filter(|path| !path.is_empty())?;
        Some(Host::connect(Path::new(&path)))
    }

    pub fn connect(path: &Path) -> io::Result<Host> {
        let stream = UnixStream::connect(path)?;
        let mut lines = BufReader::new(stream.try_clone()?).lines();
        let first = lines.next().ok_or_else(|| io::Error::other("the host proxy said nothing"))??;
        let hello: Value = serde_json::from_str(&first).map_err(io::Error::other)?;
        if hello["type"] != "hello" {
            return Err(io::Error::other(format!("the host proxy said {first} first")));
        }
        let (tx, rx) = mpsc::channel();
        std::thread::spawn(move || read(lines, tx));
        Ok(Host { hello, writer: stream, next: 1, incoming: rx, pending: Vec::new() })
    }

    /// Whether the profile gave the app `permission` now, such as `apps.launch`.
    pub fn can(&self, permission: &str) -> bool {
        self.hello["capabilities"].as_array().is_some_and(|all| all.iter().any(|p| p == permission))
    }

    /// `launcher`, `preview` (tried out from the built-in Launcher: it may only read) or `app`.
    pub fn mode(&self) -> &str {
        self.hello["mode"].as_str().unwrap_or("app")
    }

    /// Asks `method` with `params` and waits for the answer.
    pub fn call(&mut self, method: &str, params: Value) -> Result<Value, HostError> {
        let id = self.next;
        self.next += 1;
        let line = json!({ "id": id, "method": method, "params": params });
        writeln!(self.writer, "{line}").map_err(|_| HostError::gone())?;
        let deadline = Instant::now() + ANSWER_TIMEOUT;
        loop {
            let left = deadline.saturating_duration_since(Instant::now());
            match self.incoming.recv_timeout(left) {
                Ok(Message::Answer { id: answered, result }) if answered == id => return result,
                Ok(Message::Answer { .. }) => {}
                Ok(Message::Event { event, data }) => self.pending.push((event, data)),
                Ok(Message::Closed) | Err(RecvTimeoutError::Disconnected) => return Err(HostError::gone()),
                Err(RecvTimeoutError::Timeout) => {
                    return Err(HostError { code: "io_error".into(), message: format!("{method} got no answer") });
                }
            }
        }
    }

    /// The events since the last look, without waiting: `status.changed`, `downloads.changed`,
    /// `now_playing.changed`, `session.handoff` (save and quit: the screen goes to another program),
    /// and `closed` once the proxy is gone.
    pub fn events(&mut self) -> Vec<(String, Value)> {
        let mut out = std::mem::take(&mut self.pending);
        while let Ok(message) = self.incoming.try_recv() {
            match message {
                Message::Event { event, data } => out.push((event, data)),
                Message::Closed => out.push(("closed".into(), Value::Null)),
                Message::Answer { .. } => {}
            }
        }
        out
    }
}

/// Answers `apps.launch`, `apps.resume` and `system.open` say to quit now: the session starts what
/// was asked for, then this launcher again.
pub fn must_exit(answer: &Value) -> bool {
    answer["handoff"].as_str().is_some_and(|word| word.starts_with("exit_to_"))
}

fn read(lines: Lines<BufReader<UnixStream>>, tx: Sender<Message>) {
    for line in lines {
        let Ok(line) = line else { break };
        let Ok(value) = serde_json::from_str::<Value>(&line) else { continue };
        let message = if value["type"] == "event" {
            Message::Event { event: value["event"].as_str().unwrap_or_default().into(), data: value["data"].clone() }
        } else if let Some(id) = value["id"].as_u64() {
            let result = if value["ok"] == true {
                Ok(value["result"].clone())
            } else {
                let error = &value["error"];
                Err(HostError {
                    code: error["code"].as_str().unwrap_or("internal").into(),
                    message: error["message"].as_str().unwrap_or_default().into(),
                })
            };
            Message::Answer { id, result }
        } else {
            continue;
        };
        if tx.send(message).is_err() {
            return;
        }
    }
    let _ = tx.send(Message::Closed);
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::net::UnixListener;

    #[test]
    fn answers_by_id_and_keeps_the_events_that_come_first() {
        let dir = std::env::temp_dir().join(format!("launcher-sample-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("host.sock");
        let listener = UnixListener::bind(&path).unwrap();
        let proxy = std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            writeln!(stream, r#"{{"type":"hello","version":1,"mode":"launcher","capabilities":["apps.read","apps.launch"]}}"#).unwrap();
            let mut lines = BufReader::new(stream.try_clone().unwrap()).lines();
            let request: Value = serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();
            assert_eq!(request["method"], "apps.launch");
            writeln!(stream, r#"{{"type":"event","event":"session.handoff","data":{{"grace_ms":1500}}}}"#).unwrap();
            writeln!(stream, r#"{{"id":{},"ok":true,"result":{{"handoff":"exit_to_run"}}}}"#, request["id"]).unwrap();
            let request: Value = serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();
            writeln!(stream, r#"{{"id":{},"ok":false,"error":{{"code":"permission_denied","message":"no"}}}}"#, request["id"]).unwrap();
        });
        let mut host = Host::connect(&path).unwrap();
        assert_eq!(host.mode(), "launcher");
        assert!(host.can("apps.launch") && !host.can("fs.external"));
        let answer = host.call("apps.launch", json!({ "id": "io.gizlet.overeaten" })).unwrap();
        assert!(must_exit(&answer));
        assert_eq!(host.call("fs.external.volumes", json!({})).unwrap_err().code, "permission_denied");
        proxy.join().unwrap();
        // The reader sees the proxy close a moment after it does.
        let mut events = host.events();
        let deadline = Instant::now() + Duration::from_secs(5);
        while events.last().map(|(event, _)| event.as_str()) != Some("closed") && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(10));
            events.extend(host.events());
        }
        assert_eq!(events[0].0, "session.handoff");
        assert_eq!(events.last().unwrap().0, "closed");
        let _ = std::fs::remove_dir_all(dir);
    }
}
