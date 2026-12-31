#include <stdint.h>
#include <stdio.h>
#include <string.h>
// Public RSInterfaces subset for this arm64 Panther build, verified against rs_interfaces.h.
namespace OHOS::Rosen {
class RSInterfaces {
 public:
 static RSInterfaces &GetInstance();
 uint64_t GetDefaultScreenId();
 uint32_t SetScreenActiveMode(uint64_t id,uint32_t modeId);
};
}
int main(int argc,char**argv){
 if(argc!=2 || (strcmp(argv[1],"60")&&strcmp(argv[1],"90")))return 1;
 auto& rs=OHOS::Rosen::RSInterfaces::GetInstance();
 uint64_t id=rs.GetDefaultScreenId();
 if(id!=0)return 2;
 auto rc=rs.SetScreenActiveMode(id,strcmp(argv[1],"90")==0?0:1);
 printf("mode=%s rc=%u\n",argv[1],rc);
 return rc!=0;
}
