#pragma once
#include <linux/videodev2.h>
#include <linux/dma-heap.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <errno.h>
#include <unistd.h>
#include <stdint.h>
#include <string.h>
#include <vector>
#include <algorithm>
#include <memory>

// Single-context, non-secure Annex B decoder. The owner serializes send and receive.
class PantherMfc {
    bool hevc=false;
    static constexpr unsigned SRC=V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    static constexpr unsigned DST=V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    static constexpr unsigned CAP=4*1024*1024;
    struct Memory {
        int fd=-1;
        uint8_t* p=nullptr;
        unsigned size=0;
        Memory()=default;
        Memory(const Memory&)=delete;
        ~Memory(){reset();}
        void reset(){
            if(p)munmap(p,size);
            if(fd>=0)close(fd);
            p=nullptr;fd=-1;size=0;
        }
        int allocate(int heap,unsigned n){
            if(!n||n>16*1024*1024)return -EINVAL;
            size=(n+4095)&~4095u;
            dma_heap_allocation_data a{};
            a.len=size;a.fd_flags=O_RDWR|O_CLOEXEC;
            if(ioctl(heap,DMA_HEAP_IOCTL_ALLOC,&a)<0)return -errno;
            fd=a.fd;
            void *m=mmap(nullptr,size,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
            if(m==MAP_FAILED)return -errno;
            p=static_cast<uint8_t*>(m);
            return 0;
        }
    };
    int fd=-1, heap=-1;
    Memory input[4],output[32][2];
    bool busy[4]={};
    unsigned nin=0,nout=0;
    unsigned stride[2]={};
    unsigned width=0,height=0,cropX=0,cropY=0;
    bool sending=false,receiving=false,eos=false;
    std::vector<uint8_t> header;
    struct Stamp { int64_t tag,pts; };
    std::vector<Stamp> pending;
    int64_t tag=0;
    int op(unsigned long cmd,void *arg){
        int v;
        do{v=ioctl(fd,cmd,arg);}while(v<0&&errno==EINTR);
        return v<0?-errno:0;
    }
    int stream(unsigned dir,bool on){
        return op(on?VIDIOC_STREAMON:VIDIOC_STREAMOFF,&dir);
    }
    int request(unsigned type,unsigned wanted,unsigned& count){
        v4l2_requestbuffers r{};
        r.type=type;r.memory=V4L2_MEMORY_DMABUF;r.count=wanted;
        int rc=op(VIDIOC_REQBUFS,&r);
        if(rc)return rc;
        count=r.count;
        return count && count<=wanted?0:-EINVAL;
    }
    int queue(unsigned type,unsigned k,unsigned bytes,int64_t pts){
        v4l2_buffer b{};
        v4l2_plane planes[2]{};
        b.type=type;b.memory=V4L2_MEMORY_DMABUF;b.m.planes=planes;
        b.index=k;b.length=type==SRC?1:2;
        b.timestamp.tv_sec=pts/1000000;b.timestamp.tv_usec=pts%1000000;
        for(unsigned j=0;j<b.length;j++){
            auto& m=type==SRC?input[k]:output[k][j];
            planes[j].length=m.size;planes[j].m.fd=m.fd;planes[j].bytesused=bytes;
        }
        return op(VIDIOC_QBUF,&b);
    }
    // GS201 signals an in-stream resolution change by draining the capture
    // queue. Only rebuild it when MFC51_VIDEO_CHECK_STATE confirms RES_DETECT.
    // Keep the coded input queue and outstanding timestamp cookies intact.
    int handleDrain(int failure){
        v4l2_control state{};
        state.id=(0x00990000U | 0x2000)+13;
        if(eos || op(VIDIOC_G_CTRL,&state) || state.value!=1)return failure;
        int rc=stream(DST,false);
        if(rc)return rc;
        receiving=false;
        v4l2_requestbuffers release{};
        release.type=DST;
        release.memory=V4L2_MEMORY_DMABUF;
        if((rc=op(VIDIOC_REQBUFS,&release)))return rc;
        for(auto& pair:output)for(auto& plane:pair)plane.reset();
        nout=0;
        cropX=cropY=0;
        width=height=0;
        rc=initOutput();
        // No frame was produced by this dequeue. Never retry a failed setup
        // on a stopped capture queue.
        if(rc)return rc==-EAGAIN?-EIO:rc;
        return -EAGAIN;
    }
    int initOutput(){
        v4l2_format f{};
        f.type=DST;
        int rc=op(VIDIOC_G_FMT,&f);
        if(rc)return rc;
        auto& pix=f.fmt.pix_mp;
        if(pix.num_planes!=2||pix.pixelformat!=V4L2_PIX_FMT_NV12M)return -EINVAL;
        v4l2_crop c{};
        c.type=DST;
        if(!op(VIDIOC_G_CROP,&c)&&c.c.width&&c.c.height){
            width=c.c.width;height=c.c.height;cropX=c.c.left;cropY=c.c.top;
        }
        if(!width||!height||width>4096||height>4096||cropX>4096||cropY>4096||
           (width|height|cropX|cropY)&1||width+cropX>pix.width||height+cropY>pix.height)return -EINVAL;
        v4l2_control min{};
        min.id=V4L2_CID_MIN_BUFFERS_FOR_CAPTURE;
        if((rc=op(VIDIOC_G_CTRL,&min)))return rc;
        if(min.value<1||min.value>26)return -EINVAL;
        if((rc=request(DST,min.value+4,nout)))return rc;
        if(nout<static_cast<unsigned>(min.value))return -ENOMEM;
        for(unsigned j=0;j<2;j++){
            stride[j]=pix.plane_fmt[j].bytesperline?pix.plane_fmt[j].bytesperline:pix.plane_fmt[0].bytesperline;
            if(stride[j]<width+cropX || (uint64_t)stride[j]*((height+cropY)>>j)>pix.plane_fmt[j].sizeimage)return -EINVAL;
        }
        for(unsigned k=0;k<nout;k++){
            for(unsigned j=0;j<2;j++)if((rc=output[k][j].allocate(heap,pix.plane_fmt[j].sizeimage)))return rc;
            if((rc=queue(DST,k,0,0)))return rc;
        }
        if((rc=stream(DST,true)))return rc;
        receiving=true;
        return 0;
    }
public:
    int64_t verifiedCookie = 0;
    bool compareFrames = false;
    uint64_t frameDigest = 0;
    static uint64_t hashPlane(const uint8_t *data, unsigned rows, unsigned cols, unsigned pitch, uint64_t hash)
    {
        for (unsigned i = 0; i < rows; ++i) {
            const auto *row = data + i * pitch;
            for (unsigned j = 0; j < cols; ++j) {
                (void)__builtin_mul_overflow(hash ^ row[j], UINT64_C(1099511628211), &hash);
            }
        }
        return hash;
    }
    int64_t issuedCookie() const { return tag; }
    PantherMfc()=default;
    PantherMfc(const PantherMfc&)=delete;
    ~PantherMfc(){
        if(receiving)stream(DST,false);
        if(sending)stream(SRC,false);
        if(fd>=0)close(fd);
        if(heap>=0)close(heap);
    }
    enum class Codec { AVC, HEVC };
    int init(unsigned w,unsigned h,Codec codec=Codec::AVC){
        hevc=codec==Codec::HEVC;
        width=w;height=h;
        fd=open("/dev/video6",O_RDWR|O_NONBLOCK|O_CLOEXEC);
        if(fd<0)return -errno;
        heap=open("/dev/dma_heap/system-uncached",O_RDWR|O_CLOEXEC);
        if(heap<0)return -errno;
        v4l2_format dst{},src{};
        dst.type=DST;dst.fmt.pix_mp.pixelformat=V4L2_PIX_FMT_NV12M;dst.fmt.pix_mp.num_planes=2;
        src.type=SRC;src.fmt.pix_mp.pixelformat=hevc?V4L2_PIX_FMT_HEVC:V4L2_PIX_FMT_H264;src.fmt.pix_mp.num_planes=1;
        src.fmt.pix_mp.plane_fmt[0].sizeimage=CAP;
        int rc;
        if((rc=op(VIDIOC_S_FMT,&dst))||(rc=op(VIDIOC_S_FMT,&src))||(rc=request(SRC,4,nin)))return rc;
        for(unsigned i=0;i<nin;i++)if((rc=input[i].allocate(heap,CAP)))return rc;
        return 0;
    }
    int send(const uint8_t* p,unsigned n,int64_t pts){
        if(n>CAP||n+header.size()>CAP||(!p&&n))return -EINVAL;
        if(eos)return -EPIPE;
        if(!n&&!sending){eos=true;return 0;}
        if(n){
            bool vcl=false;
            for(unsigned j=2;j+1<n;j++){
                if(p[j]==1&&!p[j-1]&&!p[j-2]){
                    unsigned nal=p[j+1]&31;
                    if(hevc ? ((p[j+1]>>1)&63)<=31 : (nal>=1&&nal<=5)){vcl=true;break;}
                }
            }
            if(!vcl){header.insert(header.end(),p,p+n);return 0;}
        }
        int rc;
        if(sending){
            for(unsigned i=0;i<nin;i++){
                v4l2_buffer b{};v4l2_plane plane{};
                b.type=SRC;b.memory=V4L2_MEMORY_DMABUF;b.m.planes=&plane;b.length=1;
                rc=op(VIDIOC_DQBUF,&b);
                if(rc==-EAGAIN)break;
                if(rc||b.index>=nin)return rc?rc:-EINVAL;
                busy[b.index]=false;
            }
        }
        unsigned k=0;while(k<nin&&busy[k])k++;
        if(k==nin)return -EAGAIN;
        if(n){
            if(!header.empty())memcpy(input[k].p,header.data(),header.size());
            memcpy(input[k].p+header.size(),p,n);
            n+=header.size();
        }
        if(!n){
            // GS201 mfc_media.h: source flags EMPTY_DATA and LAST_FRAME.
            v4l2_control ctrl{};
            ctrl.id=(0x00990000U /* V4L2_CTRL_CLASS_CODEC */|0x2000)+30;
            ctrl.value=static_cast<int32_t>(0xc0000000u);
            if((rc=op(VIDIOC_S_CTRL,&ctrl)))return rc;
        }
        // Use nonzero cookies, including for legitimate PTS=0 and negative PTS.
        if(n && pending.size()>=64)return -EOVERFLOW;
        if((rc=queue(SRC,k,n,n?++tag:0)))return rc;
        if(n)pending.push_back({tag,pts});
        busy[k]=true;
        header.clear();
        if(!sending){
            if((rc=stream(SRC,true)))return rc;
            sending=true;
            if((rc=initOutput()))return rc;
        }
        if(!n)eos=true;
        return 0;
    }
    template<class Consume> int receive(Consume consume){
        if(!receiving)return eos?-EPIPE:-EAGAIN;
        v4l2_buffer b{};v4l2_plane planes[2]{};
        b.type=DST;b.memory=V4L2_MEMORY_DMABUF;b.m.planes=planes;b.length=2;
        int rc=op(VIDIOC_DQBUF,&b);
        if(rc)return rc==-EIO?handleDrain(rc):rc;
        if(b.index>=nout)return -EIO;
        if(!planes[0].bytesused && eos)return -EPIPE;
        if(!planes[0].bytesused || (b.flags&V4L2_BUF_FLAG_ERROR))return handleDrain(-EIO);
        auto& m=output[b.index];
        int64_t cookie=int64_t(b.timestamp.tv_sec)*1000000+b.timestamp.tv_usec;
        if(pending.empty())return -EIO;
        auto it=std::find_if(pending.begin(),pending.end(),[cookie](const Stamp& s){return s.tag==cookie;});
        verifiedCookie = it == pending.end() && cookie != 0 ? -1 : cookie;
        // GS201 sometimes clears the timestamp on the first reordered reference.
        // Capture is in presentation order, so use the oldest pending presentation time.
        if(it==pending.end())it=std::min_element(pending.begin(),pending.end(),
            [](const Stamp&a,const Stamp&b){return a.pts<b.pts;});
        int64_t pts=it->pts;
        pending.erase(it);
        if (compareFrames) {
            const auto *y = m[0].p + cropY * stride[0] + cropX;
            const auto *uv = m[1].p + (cropY / 2) * stride[1] + cropX;
            uint64_t hash = hashPlane(y, height, width, stride[0], UINT64_C(14695981039346656037));
            frameDigest = hashPlane(uv, height / 2, width, stride[1], hash);
        }
        rc=consume(width,height,m[0].p+cropY*stride[0]+cropX,stride[0],m[1].p+(cropY/2)*stride[1]+cropX,stride[1],
                   pts);
        return rc?rc:queue(DST,b.index,0,0);
    }
};
