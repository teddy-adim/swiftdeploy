package swiftdeploy.canary

default decision := {
  "allow": false,
  "reason": "Canary policy did not return a valid decision"
}

decision := {
  "allow": true,
  "reason": "Canary safety checks passed"
} if {
  input.error_rate <= data.limits.max_error_rate
  input.p99_latency_seconds <= data.limits.max_p99_latency_seconds
}

decision := {
  "allow": false,
  "reason": sprintf("Promotion blocked: error rate %.4f is above allowed %.4f", [input.error_rate, data.limits.max_error_rate])
} if {
  input.error_rate > data.limits.max_error_rate
}

decision := {
  "allow": false,
  "reason": sprintf("Promotion blocked: P99 latency %.3fs is above allowed %.3fs", [input.p99_latency_seconds, data.limits.max_p99_latency_seconds])
} if {
  input.p99_latency_seconds > data.limits.max_p99_latency_seconds
}