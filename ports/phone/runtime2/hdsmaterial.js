// The panther renderer has no HDS material effects. Expose the plain surface.
function materialEnum(values) {
    for (const name of Object.keys(values)) values[values[name]] = name;
    return Object.freeze(values);
}
const MaterialType = materialEnum({ NONE: 0, ADAPTIVE: 100, IMMERSIVE: 101 });
const MaterialLevel = materialEnum({ EXQUISITE: 0, GENTLE: 1, SMOOTH: 2, ADAPTIVE: 10 });

export const hdsMaterial = Object.freeze({
    MaterialType, MaterialLevel,
    getSystemMaterialTypes() { return [MaterialType.NONE]; }
});

// The system ABC loader returns the default object for native module imports.
export default { hdsMaterial };
