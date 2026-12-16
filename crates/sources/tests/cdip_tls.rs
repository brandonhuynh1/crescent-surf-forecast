//! Network smoke test: CDIP's THREDDS server must be reachable over HTTPS
//! with the OS certificate store. Run with `cargo test -p surf-sources -- --ignored`.

#[test]
#[ignore = "needs network"]
fn cdip_https_request_succeeds() {
    let resp = ureq::get("https://thredds.cdip.ucsd.edu/thredds/catalog.html")
        .timeout(std::time::Duration::from_secs(30))
        .call()
        .expect("CDIP HTTPS request should verify against the OS certificate store");
    assert_eq!(resp.status(), 200);
}
