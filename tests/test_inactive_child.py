from pathlib import Path
import subprocess
import tempfile
import os
s = (Path(__file__).resolve().parents[1] / "dual_ownership.c").read_text()
a = s[s.index("static EFI_STATUS DisplayChildInactive"):s.index("EFI_STATUS GuFindReleaseOwner")]
b = s[s.index("BOOLEAN GuSameReleaseOwner"):s.index("EFI_STATUS GuRefreshTargetPci")]
header = r'''
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
typedef uint64_t EFI_STATUS, UINT64;
typedef size_t UINTN;
typedef uint8_t UINT8;
typedef uint32_t UINT32;
typedef bool BOOLEAN;
typedef void VOID, *EFI_HANDLE;
#define TRUE true
#define FALSE false
#define EFI_ERROR(x) ((x)>>63)
#define E(n) (UINT64_C(0x8000000000000000)|(n))
#define EFI_SUCCESS 0
#define EFI_UNSUPPORTED E(3)
#define EFI_DEVICE_ERROR E(7)
#define EFI_ACCESS_DENIED E(15)
#define EFI_COMPROMISED_DATA E(33)
#define EFI_OPEN_PROTOCOL_BY_CHILD_CONTROLLER 8
#define GU_MAX_DISPLAY_CHILDREN 8
#define END_DEVICE_PATH_TYPE 127
#define END_ENTIRE_DEVICE_PATH_SUBTYPE 255
typedef struct {uint32_t Data1; uint8_t other[12];} EFI_GUID;
typedef struct {EFI_HANDLE AgentHandle,ControllerHandle;UINT32 Attributes,OpenCount;} EFI_OPEN_PROTOCOL_INFORMATION_ENTRY;
typedef struct {EFI_GUID protocol;EFI_OPEN_PROTOCOL_INFORMATION_ENTRY entry;} OWNER_RECORD;
typedef struct {UINT64 FrameBufferBase;UINTN FrameBufferSize;} Mode;
typedef struct {Mode *Mode;} EFI_GRAPHICS_OUTPUT_PROTOCOL;
typedef struct {UINT8 Type,SubType,Length[2];} EFI_DEVICE_PATH_PROTOCOL;
typedef struct {EFI_HANDLE ConsoleOutHandle,ConsoleInHandle,StandardErrorHandle;} EFI_SYSTEM_TABLE;
typedef struct {EFI_HANDLE handle; EFI_GUID protocol; VOID *gop; UINT64 framebuffer; UINTN framebuffer_size; UINT8 path_sha256[32];} GU_DISPLAY_CHILD;
typedef struct {EFI_HANDLE agent,image; VOID *base; UINT64 size; UINT32 version; VOID *stop; UINTN child_count; GU_DISPLAY_CHILD children[8];} GU_RELEASE_OWNER;
static EFI_GUID PciGuid={1,{0}},PathGuid={2,{0}},GopGuid={3,{0}};
static EFI_STATUS gs,ps,ls;
static Mode mode;
static EFI_GRAPHICS_OUTPUT_PROTOCOL gop;
static EFI_GRAPHICS_OUTPUT_PROTOCOL *gop_ptr;
static EFI_DEVICE_PATH_PROTOCOL path[2];
static EFI_HANDLE parent;
static EFI_DEVICE_PATH_PROTOCOL *path_ptr;
static int target, image, agent, child, foreign;
static EFI_STATUS hp(EFI_HANDLE h, EFI_GUID *g, VOID **out) {
  assert(h==&child);
  if(g==&GopGuid){*out=gop_ptr;return gs;}
  assert(g==&PathGuid);*out=path_ptr;return ps;
}
static EFI_STATUS locate(EFI_GUID *g, EFI_DEVICE_PATH_PROTOCOL **p, EFI_HANDLE *h) {
  assert(g==&PciGuid);assert(*p==path_ptr);*h=parent;return ls;
}
static struct {EFI_STATUS (*HandleProtocol)(EFI_HANDLE,EFI_GUID*,VOID**);EFI_STATUS (*LocateDevicePath)(EFI_GUID*,EFI_DEVICE_PATH_PROTOCOL**,EFI_HANDLE*);} bs={hp,locate};
static struct {EFI_HANDLE handle,image;typeof(bs) *bs;} Gu={&target,&image,&bs};
static BOOLEAN ConsoleHandle(EFI_SYSTEM_TABLE *t,EFI_HANDLE h){return h && (h==t->ConsoleOutHandle || h==t->ConsoleInHandle || h==t->StandardErrorHandle);}
static void GuSha256(void *p,UINTN bytes,UINT8 out[32]){memset(out,0,32); memcpy(out,p,bytes<32?bytes:32);}
static OWNER_RECORD r;
static GU_RELEASE_OWNER o;
static EFI_SYSTEM_TABLE t;
static void reset(void){
  gs=EFI_UNSUPPORTED;ps=ls=EFI_SUCCESS;
  mode=(Mode){0,0};gop.Mode=&mode;gop_ptr=NULL;
  path[0]=(EFI_DEVICE_PATH_PROTOCOL){1,1,{4,0}};
  path[1]=(EFI_DEVICE_PATH_PROTOCOL){127,255,{4,0}};
  path_ptr=path;parent=&target;
  memset(&o,0,sizeof(o));memset(&t,0,sizeof(t));
  o.agent=&agent;
  r=(OWNER_RECORD){PciGuid,{&agent,&child,8,1}};
}
'''
main = r'''
#define CHECK(condition) do {assert(condition);tests++;}while(0)
#define REJECT() CHECK(EFI_ERROR(DisplayChildInactive(&r,&o,&t)) && o.child_count==0)
int main(void){
  int tests=0;
  reset();CHECK(DisplayChildInactive(&r,&o,&t)==0 && o.child_count==1 && !o.children[0].gop);
  GU_RELEASE_OWNER first=o;
  reset();CHECK(DisplayChildInactive(&r,&o,&t)==0 && GuSameReleaseOwner(&first,&o));
  reset();path[0].SubType=2;CHECK(DisplayChildInactive(&r,&o,&t)==0 && !GuSameReleaseOwner(&first,&o));
  reset();gs=EFI_SUCCESS;gop_ptr=&gop;CHECK(DisplayChildInactive(&r,&o,&t)==0 && o.children[0].gop==&gop && !GuSameReleaseOwner(&first,&o));
  reset();gs=EFI_DEVICE_ERROR;REJECT();
  reset();gs=1;REJECT();
  reset();gop_ptr=&gop;REJECT();
  reset();gs=EFI_SUCCESS;REJECT();
  reset();gs=EFI_SUCCESS;gop_ptr=&gop;gop.Mode=NULL;REJECT();
  reset();gs=EFI_SUCCESS;gop_ptr=&gop;mode.FrameBufferBase=1;REJECT();
  reset();gs=EFI_SUCCESS;gop_ptr=&gop;mode.FrameBufferSize=1;REJECT();
  reset();gs=EFI_SUCCESS;gop_ptr=&gop;mode.FrameBufferBase=mode.FrameBufferSize=1;REJECT();
  reset();parent=&foreign;REJECT();
  reset();ps=EFI_DEVICE_ERROR;REJECT();
  reset();path_ptr=NULL;REJECT();
  reset();path[0].Length[0]=3;REJECT();
  reset();path[1].SubType=1;REJECT();
  reset();ls=EFI_DEVICE_ERROR;REJECT();
  reset();t.ConsoleOutHandle=&child;REJECT();
  reset();r.entry.AgentHandle=&foreign;REJECT();
  reset();r.entry.Attributes=1;REJECT();
  reset();r.entry.OpenCount=2;REJECT();
  reset();r.entry.ControllerHandle=&target;REJECT();
  reset();r.protocol=GopGuid;REJECT();
  reset();CHECK(DisplayChildInactive(&r,&o,&t)==0 && EFI_ERROR(DisplayChildInactive(&r,&o,&t)) && o.child_count==1);
  printf("PASS: %d synthetic inactive-child / snapshot checks\n",tests);
}
'''
with tempfile.TemporaryDirectory(prefix="gpu-unlock-mock-") as tmp:
    cfile = Path(tmp) / "test_dual.c"
    exe = Path(tmp) / "test_dual"
    cfile.write_text(header + a + b + main)
    subprocess.run(["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", "-o", str(exe), str(cfile)], check=True)
    subprocess.run([str(exe)], check=True)
