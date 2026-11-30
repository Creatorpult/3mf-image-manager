"""Create Unicode Windows shortcuts using IShellLinkW, not ANSI automation."""
import ctypes
import os
import uuid


def create_shortcut(path, target, arguments, working_directory, icon):
    if os.name != 'nt':
        raise OSError('Windows Shell Link API is only available on Windows')

    class GUID(ctypes.Structure):
        _fields_ = [('data1', ctypes.c_uint32), ('data2', ctypes.c_uint16),
                    ('data3', ctypes.c_uint16), ('data4', ctypes.c_ubyte * 8)]

    def guid(value):
        return GUID.from_buffer_copy(uuid.UUID(value).bytes_le)

    hresult = ctypes.c_long
    pointer = ctypes.c_void_p
    ole = ctypes.WinDLL('ole32')
    ole.CoInitialize.argtypes = [pointer]
    ole.CoInitialize.restype = hresult
    ole.CoUninitialize.argtypes = []
    ole.CoUninitialize.restype = None
    ole.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), pointer, ctypes.c_ulong,
                                    ctypes.POINTER(GUID), ctypes.POINTER(pointer)]
    ole.CoCreateInstance.restype = hresult
    initialized = ole.CoInitialize(None)
    if initialized < 0:
        raise ctypes.WinError(initialized & 0xffffffff)
    shell = pointer()
    persist = pointer()

    def call(interface, index, types, *values):
        table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(pointer))).contents
        method = ctypes.WINFUNCTYPE(hresult, pointer, *types)(table[index])
        result = method(interface, *values)
        if result < 0:
            raise ctypes.WinError(result & 0xffffffff)

    def release(interface):
        if interface.value:
            table = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(pointer))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, pointer)(table[2])(interface)

    try:
        clsid = guid('00021401-0000-0000-c000-000000000046')
        iid = guid('000214f9-0000-0000-c000-000000000046')
        result = ole.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(shell))
        if result < 0:
            raise ctypes.WinError(result & 0xffffffff)
        wide = ctypes.c_wchar_p
        call(shell, 20, [wide], str(target))
        call(shell, 11, [wide], arguments)
        call(shell, 9, [wide], str(working_directory))
        call(shell, 7, [wide], 'Extract, view and edit images embedded in 3MF archives')
        call(shell, 17, [wide, ctypes.c_int], str(icon), 0)
        persist_iid = guid('0000010b-0000-0000-c000-000000000046')
        call(shell, 0, [ctypes.POINTER(GUID), ctypes.POINTER(pointer)],
             ctypes.byref(persist_iid), ctypes.byref(persist))
        call(persist, 6, [wide, ctypes.c_int], str(path), 1)
    finally:
        release(persist)
        release(shell)
        ole.CoUninitialize()
