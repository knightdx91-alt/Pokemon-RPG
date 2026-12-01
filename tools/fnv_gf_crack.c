// prefixes × suffixes -> FNV-1a 64 (GF basis) matches against a sorted target list. Usage: crack targets prefixes suffixes sep
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <pthread.h>
typedef uint64_t u64;
static u64 *T; static size_t NT; static char **P, **S; static size_t NP, NS; static const char *SEP;
static u64 *PH;
static int cmp(const void *a, const void *b){u64 x=*(u64*)a,y=*(u64*)b;return x<y?-1:x>y;}
static int has(u64 h){size_t lo=0,hi=NT;while(lo<hi){size_t m=(lo+hi)/2;if(T[m]<h)lo=m+1;else hi=m;}return lo<NT&&T[lo]==h;}
static char **readl(const char *f,size_t *n){FILE*fp=fopen(f,"r");size_t cap=1<<20;char**v=malloc(cap*sizeof(char*));*n=0;char b[4096];
 while(fgets(b,sizeof b,fp)){size_t l=strlen(b);while(l&&(b[l-1]=='\n'||b[l-1]=='\r'))b[--l]=0;if(!l&&f!=0)continue;if(*n==cap){cap*=2;v=realloc(v,cap*sizeof(char*));}v[(*n)++]=strdup(b);}fclose(fp);return v;}
static pthread_mutex_t mu=PTHREAD_MUTEX_INITIALIZER; static int NTH=4;
static void *work(void *arg){long t=(long)arg;for(size_t i=t;i<NP;i+=NTH){u64 h0=PH[i];for(size_t j=0;j<NS;j++){u64 h=h0;for(const unsigned char*c=(const unsigned char*)S[j];*c;c++){h^=*c;h*=0x100000001B3ULL;}
 if(has(h)){pthread_mutex_lock(&mu);printf("%016llX\t%s%s%s\n",(unsigned long long)h,P[i],SEP,S[j]);fflush(stdout);pthread_mutex_unlock(&mu);}}}return 0;}
int main(int c,char**v){size_t n;char**t=readl(v[1],&n);T=malloc(n*8);for(size_t i=0;i<n;i++)T[i]=strtoull(t[i],0,16);NT=n;qsort(T,NT,8,cmp);
 P=readl(v[2],&NP);S=readl(v[3],&NS);SEP=c>4?v[4]:"";PH=malloc(NP*8);
 for(size_t i=0;i<NP;i++){u64 h=0xCBF29CE484222645ULL;for(const unsigned char*q=(const unsigned char*)P[i];*q;q++){h^=*q;h*=0x100000001B3ULL;}for(const unsigned char*q=(const unsigned char*)SEP;*q;q++){h^=*q;h*=0x100000001B3ULL;}PH[i]=h;}
 fprintf(stderr,"targets %zu prefixes %zu suffixes %zu\n",NT,NP,NS);pthread_t th[16];for(long i=0;i<NTH;i++)pthread_create(&th[i],0,work,(void*)i);for(int i=0;i<NTH;i++)pthread_join(th[i],0);return 0;}
