// Both DSOs contain sync_fence_static. Each constructor and destructor must
// address that DSO's own sptr, independent of the process's load order.
.protected _ZN4OHOS9SyncFence13INVALID_FENCEE
