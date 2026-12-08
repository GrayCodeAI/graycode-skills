---
name: go-review
description: Review Go code for error handling, concurrency, context use, resource cleanup and API design, using go vet and the race detector as evidence.
version: 1.0.0
author: GrayCodeAI
license: MIT
category: engineering
tags: [go, review, concurrency]
---

# Go review

Use this for changes to `.go` files. It adds Go-specific checks to a general code review.

## Run first

```bash
go build ./...
go vet ./...
go test -race ./<changed packages>/...
```

Report any failure as a finding before reading further. Use `staticcheck` or `golangci-lint` too if the repository configures them.

## Check

- **Errors:** every returned `error` is handled or deliberately discarded with `_ =` and a reason. Wrapping uses `fmt.Errorf("...: %w", err)` so callers can use `errors.Is` and `errors.As`. Sentinel comparisons use `errors.Is`, not `==`.
- **Context:** functions that block or do I/O take `ctx context.Context` as the first parameter and pass it on. No `context.Background()` deep inside request paths. Cancelled contexts stop loops and goroutines.
- **Goroutines:** every goroutine has a way to stop. Channels are closed by the sender only. `sync.WaitGroup.Add` happens before `go`. Shared maps and slices are guarded by a mutex or owned by one goroutine.
- **Cleanup:** `defer` closes files, bodies (`resp.Body.Close()`), rows and locks right after the acquire succeeds, and not inside long loops.
- **Nil and zero values:** nil maps are not written to; nil pointers are checked where callers can pass them; zero-value structs are usable or the constructor is required.
- **APIs:** exported identifiers have doc comments that start with the name. Interfaces are defined by the consumer and stay small. No exported mutable package-level state.
- **Tests:** table-driven where cases repeat; `t.Helper()` in helpers; `t.Cleanup` instead of ad-hoc teardown; no `time.Sleep` to wait for goroutines.

Report findings as `path:line`, the defect, how it fails, and the fix.
