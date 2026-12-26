#include <napi/native_api.h>
#include <hilog/log.h>
extern "C" int probe();
static napi_value run(napi_env e,napi_callback_info){
 int r=probe();
 OH_LOG_Print(LOG_APP, LOG_INFO, 0x125, "PantherJSVM", "probe=%{public}d", r);
 napi_value out; napi_create_int32(e,r,&out);return out;
}
static napi_value reg(napi_env e,napi_value exports){
 napi_value f;napi_create_function(e,"run",3,run,nullptr,&f);napi_set_named_property(e,exports,"run",f);return exports;
}
static napi_module mod={1,0,nullptr,reg,"pantherjs",nullptr,{0}};
__attribute__((constructor)) static void init(){napi_module_register(&mod);}
