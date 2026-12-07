// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (yyjson): Calls yyjson public C API; independent Clyth adapter
// See ExternalLicenses.json for revisions, original notices and license texts.
/* Optional upstream yyjson C control/provider adapter, MIT. Shipping std.json uses the separate native yyjson_clyth port. */
#include <stdint.h>
#include <stdlib.h>
#include <yyjson.h>
typedef struct {yyjson_doc *doc;char *text;size_t length;} document;
int64_t clyth_yyjson_parse(const char* text,int64_t length){if(length<0)return 0;yyjson_doc*d=yyjson_read(text,(size_t)length,0);if(!d)return 0;document *v=calloc(1,sizeof(*v));if(!v){yyjson_doc_free(d);return 0;}v->doc=d;return (int64_t)(intptr_t)v;}
int64_t clyth_yyjson_write(int64_t raw){document*v=(void*)(intptr_t)raw;if(!v)return -1;free(v->text);v->text=yyjson_write(v->doc,0,&v->length);return v->text?(int64_t)v->length:-1;}
const char*clyth_yyjson_text(int64_t raw){document*v=(void*)(intptr_t)raw;return v&&v->text?v->text:"";}
int32_t clyth_yyjson_kind(int64_t raw){document*v=(void*)(intptr_t)raw;return v?(int32_t)yyjson_get_type(yyjson_doc_get_root(v->doc)):0;}
void clyth_yyjson_free(int64_t raw){document*v=(void*)(intptr_t)raw;if(v){free(v->text);yyjson_doc_free(v->doc);free(v);}}
/* Public DOM traversal only: one count per value, keys are not extra values. */
static int64_t count_values(yyjson_val *value){
 if(!value)return 0;int64_t total=1;size_t index,max;yyjson_val *child,*key;
 if(yyjson_is_arr(value)){yyjson_arr_foreach(value,index,max,child){total+=count_values(child);}}
 else if(yyjson_is_obj(value)){yyjson_obj_foreach(value,index,max,key,child){(void)key;total+=count_values(child);}}
 return total;
}
int64_t clyth_yyjson_traverse(int64_t raw){document*v=(void*)(intptr_t)raw;return v?count_values(yyjson_doc_get_root(v->doc)):0;}
