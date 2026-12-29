// Map view is not available on this system. Rendering a map must fail explicitly,
// never silently draw nothing and never report success.
function unavailable() {
    throw Object.assign(new Error('Map service unavailable'), { code: 801 });
}

export function MapComponent() {
    unavailable();
}
