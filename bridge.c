// Generic CPython ABI for synchronous Blood entry points. No protocol state lives here.
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdint.h>

extern uint64_t pulse_dispatch(int64_t, uint64_t, uint64_t, uint64_t, uint64_t);
extern int blood_last_trap_code(void);

// Every handle is valid until this entry returns. Each nested call owns its
// own roots so reentrant Python calls cannot invalidate the caller's borrows.
// The keys are static Blood C-string literals. Cache only those literals,
// never values received from a peer. Module state owns the strong references.
typedef struct { const char *key; PyObject *value; } Literal;
typedef struct { Literal text[1024], bytes[256]; } Literals;
typedef struct {
    Literals *cache;
    PyObject *small[128], **refs;
    size_t len, cap;
} Frame;
static _Thread_local Frame *frame;
typedef PyObject *Obj;
static Obj keep(Obj o) {
    if (!o) return Py_None;
    Frame *f = frame;
    if (f->len == f->cap) {
        Obj *p = PyMem_Malloc(sizeof(Obj) * f->cap * 2);
        if (!p) { Py_DECREF(o); PyErr_NoMemory(); return Py_None; }
        memcpy(p, f->refs, f->len * sizeof(Obj));
        if (f->refs != f->small) PyMem_Free(f->refs);
        f->refs = p;
        f->cap *= 2;
    }
    f->refs[f->len++] = o;
    return o;
}
#define GUARD if (PyErr_Occurred()) return Py_None
Obj py_arg(Obj a, int64_t i) {
    GUARD;
    // Tuples are immutable and their owner is rooted for the entire callback.
    if (PyTuple_CheckExact(a) && i >= 0 && i < PyTuple_GET_SIZE(a)) return PyTuple_GET_ITEM(a,i);
    return keep(PySequence_GetItem(a,i));
}
Obj py_num(int64_t i) { GUARD; return keep(PyLong_FromLongLong(i)); }
Obj py_step(int64_t i, Obj v) {
    GUARD;
    if (i == 0 && v == Py_None) return Py_None;
    Obj step = py_num(i);
    GUARD;
    return keep(PyTuple_Pack(2,step,v));
}
Obj py_call(Obj f, Obj a, Obj b, Obj c, Obj d) {
    GUARD;
    Obj args[] = {a,b,c,d};
    return keep(PyObject_Vectorcall(f,args,d?4:c?3:b?2:a?1:0,NULL));
}

Obj py_nil(void) { return Py_None; }
static Obj literal(const char *s, int bytes) {
    uintptr_t k = (uintptr_t)s;
    size_t pos = (k ^ (k >> 7) ^ (k >> 13)) & (bytes ? 255 : 1023);
    Literal *table = bytes ? frame->cache->bytes : frame->cache->text;
    // No eviction. Existing borrows remain valid across reentrant callbacks.
    for (int i = 0; i < 8; i++) {
        Literal *slot = &table[(pos+i) & (bytes ? 255 : 1023)];
        if (slot->key == s) return slot->value;
        if (!slot->key) {
            Obj o = bytes ? PyBytes_FromString(s) : PyUnicode_InternFromString(s);
            if (!o) return Py_None;
            slot->value = o;
            slot->key = s;
            return o;
        }
    }
    return keep(bytes ? PyBytes_FromString(s) : PyUnicode_FromString(s));
}
Obj py_mod(const char *s) {
    GUARD;
    Obj name = literal(s,0);
    GUARD;
    Obj m = PyDict_GetItemWithError(PyImport_GetModuleDict(),name);
    if (m) return keep(Py_NewRef(m));
    GUARD;
    return keep(PyImport_ImportModule(s));
}
Obj py_format(Obj fmt, Obj value) { GUARD; return keep(PyNumber_Remainder(fmt,value)); }
// Pass a read-only byte span to Blood only for the duration of the call.
int64_t py_visit(Obj data, int64_t (*visit)(const unsigned char *, size_t)) {
    if (PyErr_Occurred()) return -1;
    if (!PyBytes_Check(data)) {
        PyErr_SetString(PyExc_TypeError,"expected bytes");
        return -1;
    }
    return visit((const unsigned char *)PyBytes_AS_STRING(data), PyBytes_GET_SIZE(data));
}
Obj py_next(Obj it) { GUARD; Obj x = PyIter_Next(it); return x ? keep(x) : Py_None; }
int py_contains(Obj a, Obj b) { return !PyErr_Occurred() && PySequence_Contains(a,b)>0; }
Obj py_add(Obj a, Obj b) { GUARD; return keep(PyNumber_Add(a,b)); }
Obj py_slice(Obj a, int64_t n, int64_t m) { GUARD; return keep(PySequence_GetSlice(a,n,m)); }
Obj py_bool(int v) { return v ? Py_True : Py_False; }
Obj py_str(const char *s) { GUARD; return literal(s,0); }
Obj py_bytes(const char *s) { GUARD; return literal(s,1); }
Obj py_dict(void) { GUARD; return keep(PyDict_New()); }
Obj py_list(void) { GUARD; return keep(PyList_New(0)); }
int py_immutable_bytes(Obj v) { return PyBytes_CheckExact(v); }
Obj py_method(Obj, const char *, Obj);
void py_append(Obj a, Obj item) {
    if (!PyErr_Occurred()) PyList_Append(a,item);
}
Obj py_pair(Obj a, Obj b) { GUARD; return keep(PyTuple_Pack(2,a,b)); }
// Concatenate three immutable byte strings with one allocation. Preserve
// bytes.join semantics for bytes-like objects such as memoryview.
Obj py_concat3(Obj a, Obj b, Obj c) {
    GUARD;
    if (!(PyBytes_CheckExact(a) && PyBytes_CheckExact(b) && PyBytes_CheckExact(c))) {
        Obj seq = keep(PyTuple_Pack(3,a,b,c));
        GUARD;
        Obj empty = keep(PyBytes_FromStringAndSize("",0));
        GUARD;
        return py_method(empty, "join", seq);
    }
    Py_ssize_t x=PyBytes_GET_SIZE(a), y=PyBytes_GET_SIZE(b), z=PyBytes_GET_SIZE(c);
    if (x>PY_SSIZE_T_MAX-y || x+y>PY_SSIZE_T_MAX-z) {
        PyErr_SetString(PyExc_OverflowError,"combined byte strings too long");
        return Py_None;
    }
    Obj result = PyBytes_FromStringAndSize(NULL,x+y+z);
    if (!result) return Py_None;
    char *out = PyBytes_AS_STRING(result);
    memcpy(out,PyBytes_AS_STRING(a),x);
    memcpy(out+x,PyBytes_AS_STRING(b),y);
    memcpy(out+x+y,PyBytes_AS_STRING(c),z);
    return keep(result);
}
static Obj lookup(Obj d, const char *s) {
    GUARD;
    if (!PyDict_Check(d)) { PyErr_SetString(PyExc_TypeError,"expected dict"); return Py_None; }
    Obj key = literal(s,0);
    GUARD;
    Obj v = PyDict_GetItemWithError(d,key);
    return v ? v : Py_None;
}
Obj py_get(Obj d, const char *s) {
    Obj v = lookup(d,s);
    return v == Py_None ? v : keep(Py_NewRef(v));
}
int py_flag(Obj d, const char *s) {
    Obj v = lookup(d,s);
    if (v == Py_None || v == Py_False) return 0;
    if (v == Py_True) return 1;
    // Truth testing arbitrary objects can run reentrant Python.
    return PyObject_IsTrue(keep(Py_NewRef(v))) > 0;
}
void py_set(Obj d, const char *s, Obj v) {
    if (PyErr_Occurred()) return;
    Obj key = literal(s,0);
    if (!PyErr_Occurred()) PyDict_SetItem(d,key,v);
}
Obj py_attr(Obj o, const char *s) {
    GUARD;
    Obj key = literal(s,0);
    GUARD;
    return keep(PyObject_GetAttr(o,key));
}
// Call through the method descriptor without allocating a bound method.
Obj py_method(Obj obj, const char *s, Obj arg) {
    GUARD;
    Obj name = literal(s,0);
    GUARD;
    return keep(arg ? PyObject_CallMethodOneArg(obj,name,arg)
                    : PyObject_CallMethodNoArgs(obj,name));
}
Obj py_copy(Obj d) { GUARD; return keep(PyDict_Copy(d)); }
int py_lt(Obj a, Obj b) { return !PyErr_Occurred() && PyObject_RichCompareBool(a,b,Py_LT)>0; }
Obj py_kw(Obj f, Obj kw) {
    GUARD;
    Obj a = keep(PyTuple_New(0));
    GUARD;
    return keep(PyObject_Call(f,a,kw));
}
int64_t py_len(Obj v) { return PyErr_Occurred() ? 0 : PyObject_Length(v); }
int64_t py_int(Obj v) { return PyErr_Occurred() ? 0 : PyLong_AsLongLong(v); }
int py_truth(Obj o) { return !PyErr_Occurred() && PyObject_IsTrue(o)>0; }
int py_eq(Obj a, Obj b) { return !PyErr_Occurred() && PyObject_RichCompareBool(a,b,Py_EQ)>0; }
int py_is(Obj a, Obj cls) { return !PyErr_Occurred() && PyObject_IsInstance(a,cls)>0; }
Obj py_error(void) {
    if (!PyErr_Occurred()) return Py_None;
    return keep(PyErr_GetRaisedException());
}
void py_raise(Obj e) {
    if (!PyErr_Occurred()) {
        if (PyExceptionInstance_Check(e)) PyErr_SetRaisedException(Py_NewRef(e));
        else PyErr_SetString(PyExc_TypeError, "expected exception instance");
    }
}

static Obj dispatch(Obj self, Obj const *args, Py_ssize_t n) {
    if (n<2 || n>5) return PyErr_Format(PyExc_TypeError,"expected operation, state and up to three arguments");
    long op = PyLong_AsLong(args[0]);
    if (PyErr_Occurred()) return NULL;
    Frame local, *outer = frame;
    local.cache = PyModule_GetState(self);
    local.refs = local.small;
    local.len = 0;
    local.cap = sizeof(local.small)/sizeof(*local.small);
    frame = &local;
    // CPython owns these borrowed vectorcall arguments until dispatch returns.
    Obj ret = (Obj)(uintptr_t)pulse_dispatch(op, (uintptr_t)args[1],
        (uintptr_t)(n>2 ? args[2] : Py_None), (uintptr_t)(n>3 ? args[3] : Py_None),
        (uintptr_t)(n>4 ? args[4] : Py_None));
    int trap = blood_last_trap_code();
    if (trap) PyErr_Format(PyExc_RuntimeError,"Blood trap %d",trap);
    Obj result = PyErr_Occurred() ? NULL : Py_NewRef(ret ? ret : Py_None);
    frame = outer;
    while (local.len) Py_DECREF(local.refs[--local.len]);
    if (local.refs != local.small) PyMem_Free(local.refs);
    return result;
}
static PyMethodDef methods[] = {
    {"dispatch",(PyCFunction)(void (*)(void))dispatch,METH_FASTCALL,"Invoke a Blood callback."},
    {NULL,NULL,0,NULL}
};
static void free_literals(void *m) {
    Literals *cache = PyModule_GetState((Obj)m);
    if (!cache) return;
    for (size_t i=0; i<1024; i++) Py_XDECREF(cache->text[i].value);
    for (size_t i=0; i<256; i++) Py_XDECREF(cache->bytes[i].value);
}
static struct PyModuleDef mod = {
    PyModuleDef_HEAD_INIT,"_native",NULL,sizeof(Literals),methods,
    .m_free=free_literals
};
PyMODINIT_FUNC PyInit__native(void) { return PyModule_Create(&mod); }
