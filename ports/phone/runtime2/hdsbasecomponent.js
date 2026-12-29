// Reuse ArkUI's normal tab layout, controller, gestures and event dispatch.
// HDS floating decoration is unavailable. Keep the in-flow tab bar instead.
export class HdsTabs extends globalThis.Tabs {
    static barFloatingStyle() { return this; }
}
export default { HdsTabs };
