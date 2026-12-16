//! The Store's public catalog, which needs no permission: ask `gizlet network site` for the origin
//! the device uses (gizlet.io or the official mirror its region picked), then its public API, with
//! the base system's `curl` as Gizlet OS's own Store does, so the app carries no TLS of its own.
//! Installing goes through the built-in Store (`system.open("store/detail/KEY")`) or
//! `gizlet store install LINK`, which asks the person on screen first.

use serde_json::Value;
use std::process::Command;

/// A gizlet as the Store lists it.
#[derive(Clone, Debug, PartialEq)]
pub struct Pick {
    pub name: String,
    /// Its key, such as `github.com/gizlet/overeaten`, for `system.open("store/detail/KEY")`.
    pub repo: String,
}

/// The origin first-party requests go to: `gizlet network site`, else `GIZLET_MIRROR` or gizlet.io
/// on a computer without the CLI.
pub fn site() -> String {
    let printed = Command::new("gizlet").args(["network", "site"]).output().ok().filter(|out| out.status.success());
    printed
        .and_then(|out| String::from_utf8(out.stdout).ok())
        .map(|text| text.trim().to_string())
        .filter(|origin| origin.starts_with("https://") || origin.starts_with("http://"))
        .or_else(|| std::env::var("GIZLET_MIRROR").ok().filter(|origin| !origin.is_empty()))
        .unwrap_or_else(|| "https://gizlet.io".into())
}

/// The listed apps with the most Fame, at most `limit`.
pub fn picks(limit: usize) -> Result<Vec<Pick>, String> {
    let url = format!("{}/api/v1/gizlets?kind=app&sort=score&limit={limit}", site());
    let out = Command::new("curl").args(["-fsSL", "--max-time", "15", &url]).output().map_err(|e| format!("curl: {e}"))?;
    if !out.status.success() {
        return Err(format!("curl: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    let catalog: Value = serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())?;
    Ok(parse(&catalog))
}

fn parse(catalog: &Value) -> Vec<Pick> {
    let gizlets = catalog["gizlets"].as_array().map(Vec::as_slice).unwrap_or_default();
    gizlets
        .iter()
        .filter_map(|g| Some(Pick { name: g["name"].as_str()?.into(), repo: g["repo"].as_str()?.into() }))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_catalog_as_the_api_returns_it() {
        let catalog = serde_json::json!({ "gizlets": [
            { "repo": "github.com/gizlet/overeaten", "name": "Overeaten", "permissions": [] },
            { "repo": "github.com/x/broken" },
        ] });
        assert_eq!(parse(&catalog), [Pick { name: "Overeaten".into(), repo: "github.com/gizlet/overeaten".into() }]);
        assert!(parse(&serde_json::json!({ "error": "x" })).is_empty());
    }
}
