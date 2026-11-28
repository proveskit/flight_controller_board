//! nroute: the rule-aware negotiated router. Hard limits (via count between two parts, pairs side by side, clearance,
//! H / V / 45, keep-aways) are the search's state space and block maps; only length, detours, neighbours and layer are costs.
pub mod grid;
pub mod io;
pub mod route;
pub mod search;

#[cfg(test)]
mod tests;
