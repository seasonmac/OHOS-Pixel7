#ifndef SA30_RUNTIME_GATE_H
#define SA30_RUNTIME_GATE_H

namespace sa30 {
constexpr int ID = 65941;
constexpr char16_t DESCRIPTOR[] = u"ohos.sa30";
template <class ConsumeToken>
bool Allowed(bool local, int uid, ConsumeToken consume)
{
    return local && (uid == 1041 || uid == 1013) && consume() == DESCRIPTOR;
}

template <class Registry, class Object>
bool Register(Registry &manager, const Object &object, bool native)
{
    // Samgr AddSystemAbility replaces existing entries. Reserve a dedicated ID in policy.
    if (!native || manager.CheckSystemAbility(ID)) return false;
    return manager.AddSystemAbility(ID, object) == 0 && manager.CheckSystemAbility(ID) == object;
}

template <class Registry, class Object>
bool Unregister(Registry &manager, const Object &object)
{
    if (manager.CheckSystemAbility(ID) != object) return false;
    return manager.RemoveSystemAbility(ID) == 0 && manager.CheckSystemAbility(ID) != object;
}
}
#endif
