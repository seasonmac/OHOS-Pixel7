// API surface for devices without an Account Kit authentication service.
// Never send request data off device or construct successful credentials.
function numericEnum(values) {
    for (const key of Object.keys(values)) values[values[key]] = key;
    return Object.freeze(values);
}
const AuthenticationErrorCode = numericEnum({
    ACCOUNT_NOT_LOGGED_IN: 1001502001, APP_NOT_AUTHORIZED: 1001502002,
    PARAMETER_INVALID: 1001502003, NETWORK_ERROR: 1001502005,
    INTERNAL_ERROR: 1001502009, PACKAGE_FINGERPRINT_CHECK_ERROR: 1001500001,
    USER_CANCELED: 1001502012, SCOPE_OR_PERMISSION_NOT_REQUESTED: 1001502014,
    DUPLICATE_REQUEST_REJECTED: 1001500002, SCOPE_OR_PERRMISSION_UNSUPPORTED: 1001500003,
    UNSUPPORTED: 1001500004, REQUEST_RESTRICTED: 1001500005
});

function unavailable() {
    const error = new Error('Huawei account authentication is unavailable on this device');
    error.name = 'BusinessError';
    error.code = AuthenticationErrorCode.UNSUPPORTED;
    return error;
}

class AuthenticationRequest {}
class LoginWithHuaweiIDRequest extends AuthenticationRequest {}
class AuthorizationWithHuaweiIDRequest extends AuthenticationRequest {}
class CancelAuthorizationRequest extends AuthenticationRequest {}

class HuaweiIDProvider {
    createLoginWithHuaweiIDRequest() { return new LoginWithHuaweiIDRequest(); }
    createAuthorizationWithHuaweiIDRequest() { return new AuthorizationWithHuaweiIDRequest(); }
    createCancelAuthorizationRequest() { return new CancelAuthorizationRequest(); }
    getHuaweiIDState() { return Promise.reject(unavailable()); }
    getMobileNumberConsistency() { return Promise.reject(unavailable()); }
}

class AuthenticationController {
    executeRequest(request, callback) {
        if (typeof callback === 'function') {
            Promise.resolve().then(() => callback(unavailable(), undefined));
            return;
        }
        return Promise.reject(unavailable());
    }
}

export default {
    HuaweiIDProvider, AuthenticationController, AuthenticationErrorCode,
    LoginWithHuaweiIDRequest, AuthorizationWithHuaweiIDRequest, CancelAuthorizationRequest,
    State: numericEnum({ UNLOGGED_IN: 0, AUTHORIZED: 1, UNAUTHORIZED: 2 }),
    IdType: numericEnum({ USER_ID: 1, OPEN_ID: 2, UNION_ID: 3 }),
    IdTokenSignAlgorithm: numericEnum({ PS256: 1, RS256: 2 }),
    ConsistencyState: numericEnum({ CONSISTENT: 0, INCONSISTENT_WITH_DEVICES: 1, INCONSISTENT: 2 })
};
