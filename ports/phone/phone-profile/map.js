// Only local calculations. No location queries or simulated location results.
function calculateDistance(from, to) {
    const rad = Math.PI / 180;
    const a = Math.sin((to.latitude - from.latitude) * rad / 2) ** 2 +
        Math.cos(from.latitude * rad) * Math.cos(to.latitude * rad) *
        Math.sin((to.longitude - from.longitude) * rad / 2) ** 2;
    return 12742000 * Math.asin(Math.sqrt(Math.min(1, a)));
}

function unsupported() {
    throw Object.assign(new Error('Map service unavailable'), {code: 801});
}

export default Object.freeze({
    calculateDistance,
    convertCoordinateSync: unsupported,
    async convertCoordinate() { unsupported(); },
    async rectifyCoordinate() { unsupported(); }
});
