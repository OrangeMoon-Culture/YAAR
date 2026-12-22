#include "string.h"
/* Freestanding WASM shims. The application never imports browser memory. */
void *memcpy(void *dst,const void *src,size_t n){
 unsigned char *p=dst;
 const unsigned char *s=src;
 for(size_t i=0;i<n;i++)p[i]=s[i];
 return dst;
}
void *memset(void *dst,int v,size_t n){
 unsigned char *p=dst;
 for(size_t i=0;i<n;i++)p[i]=(unsigned char)v;
 return dst;
}
int memcmp(const void *a,const void *b,size_t n){
 const unsigned char *x=a,*y=b;
 for(size_t i=0;i<n;i++)if(x[i]!=y[i])return x[i]-y[i];
 return 0;
}
