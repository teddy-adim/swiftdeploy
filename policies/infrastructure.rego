package swiftdeploy.infrastructure

default decision := {
  "allow": false,
  "reason": "Infrastructure policy did not return a valid decision"
}

decision := {
  "allow": true,
  "reason": "Infrastructure checks passed"
} if {
  input.disk_free_gb >= data.limits.min_disk_free_gb
  input.cpu_load <= data.limits.max_cpu_load
}

decision := {
  "allow": false,
  "reason": sprintf("Deployment blocked: disk free %vGB is below required %vGB", [input.disk_free_gb, data.limits.min_disk_free_gb])
} if {
  input.disk_free_gb < data.limits.min_disk_free_gb
}

decision := {
  "allow": false,
  "reason": sprintf("Deployment blocked: CPU load %v is above allowed %v", [input.cpu_load, data.limits.max_cpu_load])
} if {
  input.cpu_load > data.limits.max_cpu_load
}