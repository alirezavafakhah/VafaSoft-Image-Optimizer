// VafaSoft Image Optimizer Pro - 64-bit COM Shell Extension (IShellExtInit + IContextMenu)
// Compatible with Windows File Explorer, GPSoft Directory Opus, and third-party file managers.

#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shlobj.h>
#include <shellapi.h>
#include <shlwapi.h>
#include <strsafe.h>
#include <string>
#include <vector>
#include <algorithm>
#include <cwctype>

#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "shlwapi.lib")
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "advapi32.lib")

// {A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}
static const GUID CLSID_VafaSoftShellExt = {
    0xa7b4d912, 0x3e6f, 0x4c8a, { 0x9b, 0x15, 0x7d, 0x2e, 0x4f, 0x8a, 0x1c, 0x30 }
};
static const wchar_t* CLSID_STR = L"{A7B4D912-3E6F-4C8A-9B15-7D2E4F8A1C30}";
static const wchar_t* REG_CONFIG_KEY = L"Software\\VafaSoft\\ImageOptimizer";

static HINSTANCE g_hInst = nullptr;
static LONG g_cDllRef = 0;

// ==================== UTF-8 & Minimal JSON Helpers ====================

static std::wstring Utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";
    int len = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), nullptr, 0);
    if (len <= 0) return L"";
    std::wstring w(len, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), &w[0], len);
    return w;
}

static std::string ReadFileBytes(const std::wstring& path) {
    HANDLE hFile = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hFile == INVALID_HANDLE_VALUE) return "";
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(hFile, &sz) || sz.QuadPart <= 0 || sz.QuadPart > 2 * 1024 * 1024) {
        CloseHandle(hFile);
        return "";
    }
    std::string buf((size_t)sz.QuadPart, '\0');
    DWORD readBytes = 0;
    ReadFile(hFile, &buf[0], (DWORD)sz.QuadPart, &readBytes, nullptr);
    CloseHandle(hFile);
    buf.resize(readBytes);
    return buf;
}

static std::string ParseJsonStringAt(const std::string& json, size_t& pos) {
    if (pos >= json.size() || json[pos] != '"') return "";
    ++pos;
    std::string out;
    while (pos < json.size()) {
        char c = json[pos++];
        if (c == '"') break;
        if (c == '\\' && pos < json.size()) {
            char esc = json[pos++];
            switch (esc) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u':
                    if (pos + 4 <= json.size()) {
                        unsigned int cp = 0;
                        for (int i = 0; i < 4; ++i) {
                            char h = json[pos + i];
                            cp <<= 4;
                            if (h >= '0' && h <= '9') cp |= (h - '0');
                            else if (h >= 'a' && h <= 'f') cp |= (h - 'a' + 10);
                            else if (h >= 'A' && h <= 'F') cp |= (h - 'A' + 10);
                        }
                        pos += 4;
                        if (cp < 0x80) {
                            out.push_back((char)cp);
                        } else if (cp < 0x800) {
                            out.push_back((char)(0xC0 | (cp >> 6)));
                            out.push_back((char)(0x80 | (cp & 0x3F)));
                        } else {
                            out.push_back((char)(0xE0 | (cp >> 12)));
                            out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
                            out.push_back((char)(0x80 | (cp & 0x3F)));
                        }
                    }
                    break;
                default: out.push_back(esc); break;
            }
        } else {
            out.push_back(c);
        }
    }
    return out;
}

static std::string FindJsonStringValue(const std::string& obj, const std::string& key) {
    std::string needle = "\"" + key + "\"";
    size_t kpos = obj.find(needle);
    if (kpos == std::string::npos) return "";
    size_t colon = obj.find(':', kpos + needle.size());
    if (colon == std::string::npos) return "";
    size_t q = obj.find('"', colon + 1);
    if (q == std::string::npos) return "";
    return ParseJsonStringAt(obj, q);
}

static int FindJsonIntValue(const std::string& obj, const std::string& key, int defVal) {
    std::string needle = "\"" + key + "\"";
    size_t kpos = obj.find(needle);
    if (kpos == std::string::npos) return defVal;
    size_t colon = obj.find(':', kpos + needle.size());
    if (colon == std::string::npos) return defVal;
    size_t p = colon + 1;
    while (p < obj.size() && (obj[p] == ' ' || obj[p] == '\t' || obj[p] == '\r' || obj[p] == '\n')) ++p;
    if (p >= obj.size() || (obj[p] < '0' || obj[p] > '9')) return defVal;
    return atoi(obj.c_str() + p);
}

struct MenuProfile {
    std::wstring id;
    std::wstring title;
    int mode = 1;
};

struct MenuConfig {
    std::wstring cmdPrefix;
    std::wstring menuTitle = L"VafaSoft Image Optimizer";
    std::wstring openTitle = L"Open in VafaSoft Image Optimizer";
    std::wstring iconPath;
    std::vector<MenuProfile> profiles;
};

static std::wstring GetDllDir() {
    wchar_t buf[MAX_PATH]{};
    GetModuleFileNameW(g_hInst, buf, MAX_PATH);
    PathRemoveFileSpecW(buf);
    return buf;
}

static std::wstring ResolveConfigJsonPath() {
    // 1. Check HKCU then HKLM for ConfigJsonPath
    const HKEY roots[2] = { HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE };
    for (HKEY root : roots) {
        HKEY hKey = nullptr;
        if (RegOpenKeyExW(root, REG_CONFIG_KEY, 0, KEY_READ, &hKey) == ERROR_SUCCESS) {
            wchar_t val[MAX_PATH * 2]{};
            DWORD sz = sizeof(val);
            DWORD type = 0;
            if (RegQueryValueExW(hKey, L"ConfigJsonPath", nullptr, &type, (LPBYTE)val, &sz) == ERROR_SUCCESS && type == REG_SZ) {
                RegCloseKey(hKey);
                if (PathFileExistsW(val)) return val;
            } else {
                RegCloseKey(hKey);
            }
        }
    }

    // 2. Fallback relative to DLL directory (e.g. {app}\assets\VafaSoftShellExt64.dll -> {app}\config\context_menu.json)
    std::wstring dllDir = GetDllDir();
    std::wstring cand1 = dllDir + L"\\..\\config\\context_menu.json";
    if (PathFileExistsW(cand1.c_str())) return cand1;
    std::wstring cand2 = dllDir + L"\\config\\context_menu.json";
    if (PathFileExistsW(cand2.c_str())) return cand2;
    return cand1;
}

static MenuConfig LoadMenuConfig() {
    MenuConfig cfg;
    std::wstring jsonPath = ResolveConfigJsonPath();
    std::string raw = ReadFileBytes(jsonPath);
    if (raw.empty()) return cfg;

    std::string v = FindJsonStringValue(raw, "cmd_prefix");
    if (!v.empty()) cfg.cmdPrefix = Utf8ToWide(v);
    v = FindJsonStringValue(raw, "menu_title");
    if (!v.empty()) cfg.menuTitle = Utf8ToWide(v);
    v = FindJsonStringValue(raw, "open_title");
    if (!v.empty()) cfg.openTitle = Utf8ToWide(v);
    v = FindJsonStringValue(raw, "icon_path");
    if (!v.empty()) cfg.iconPath = Utf8ToWide(v);

    size_t arrPos = raw.find("\"profiles\"");
    if (arrPos != std::string::npos) {
        size_t lb = raw.find('[', arrPos);
        if (lb != std::string::npos) {
            // Find matching ']' outside of JSON string literals
            size_t rb = std::string::npos;
            bool inStr = false;
            int depth = 0;
            for (size_t i = lb; i < raw.size(); ++i) {
                char c = raw[i];
                if (inStr) {
                    if (c == '\\' && i + 1 < raw.size()) { ++i; continue; }
                    if (c == '"') inStr = false;
                } else {
                    if (c == '"') inStr = true;
                    else if (c == '[') ++depth;
                    else if (c == ']') {
                        --depth;
                        if (depth == 0) { rb = i; break; }
                    }
                }
            }

            if (rb != std::string::npos) {
                size_t cur = lb + 1;
                while (cur < rb) {
                    // Find next '{' outside string
                    size_t ob = std::string::npos;
                    inStr = false;
                    for (size_t i = cur; i < rb; ++i) {
                        char c = raw[i];
                        if (inStr) {
                            if (c == '\\' && i + 1 < rb) { ++i; continue; }
                            if (c == '"') inStr = false;
                        } else {
                            if (c == '"') inStr = true;
                            else if (c == '{') { ob = i; break; }
                        }
                    }
                    if (ob == std::string::npos) break;

                    // Find matching '}' outside string
                    size_t cb = std::string::npos;
                    inStr = false;
                    int objDepth = 0;
                    for (size_t i = ob; i < rb; ++i) {
                        char c = raw[i];
                        if (inStr) {
                            if (c == '\\' && i + 1 < rb) { ++i; continue; }
                            if (c == '"') inStr = false;
                        } else {
                            if (c == '"') inStr = true;
                            else if (c == '{') ++objDepth;
                            else if (c == '}') {
                                --objDepth;
                                if (objDepth == 0) { cb = i; break; }
                            }
                        }
                    }
                    if (cb == std::string::npos) break;

                    std::string item = raw.substr(ob, cb - ob + 1);
                    MenuProfile mp;
                    mp.id = Utf8ToWide(FindJsonStringValue(item, "id"));
                    mp.title = Utf8ToWide(FindJsonStringValue(item, "title"));
                    mp.mode = FindJsonIntValue(item, "mode", 1);
                    if (!mp.id.empty() && !mp.title.empty()) {
                        cfg.profiles.push_back(mp);
                    }
                    cur = cb + 1;
                }
            }
        }
    }
    return cfg;
}

// ==================== Smart File Header Inspection ====================

static std::wstring LowerExt(const std::wstring& path) {
    const wchar_t* ext = PathFindExtensionW(path.c_str());
    if (!ext) return L"";
    std::wstring s(ext);
    std::transform(s.begin(), s.end(), s.begin(), ::towlower);
    return s;
}

static bool IsSupportedImageFile(const std::wstring& path) {
    std::wstring ext = LowerExt(path);
    return ext == L".jpg" || ext == L".jpeg" || ext == L".png" || ext == L".bmp" ||
           ext == L".webp" || ext == L".tif" || ext == L".tiff" || ext == L".pcx" ||
           ext == L".gif" || ext == L".psd";
}

static bool IsMode1BlockedForFile(const std::wstring& path) {
    std::wstring ext = LowerExt(path);
    if (ext == L".psd" || ext == L".gif" || ext == L".pcx") {
        return true;
    }

    // Read up to 32 bytes for PNG/BMP indexed-color detection
    HANDLE hFile = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hFile == INVALID_HANDLE_VALUE) return false;
    BYTE hdr[32]{};
    DWORD nRead = 0;
    ReadFile(hFile, hdr, sizeof(hdr), &nRead, nullptr);
    CloseHandle(hFile);

    if (ext == L".png" && nRead >= 26) {
        // PNG signature + IHDR: bit_depth at offset 24, color_type at offset 25
        static const BYTE sig[8] = { 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A };
        if (memcmp(hdr, sig, 8) == 0) {
            BYTE bitDepth = hdr[24];
            BYTE colorType = hdr[25];
            if (colorType == 3 || (colorType == 0 && bitDepth == 1)) {
                return true;
            }
        }
    } else if (ext == L".bmp" && nRead >= 30) {
        // BMP 'BM' + biBitCount (16-bit LE at offset 28)
        if (hdr[0] == 'B' && hdr[1] == 'M') {
            WORD bpp = (WORD)hdr[28] | ((WORD)hdr[29] << 8);
            if (bpp > 0 && bpp <= 8) {
                return true;
            }
        }
    }
    return false;
}

// ==================== 32-bit ARGB Icon Helper ====================

static HBITMAP CreateMenuBitmapFromIco(const std::wstring& icoPath) {
    if (icoPath.empty() || !PathFileExistsW(icoPath.c_str())) return nullptr;
    int cx = GetSystemMetrics(SM_CXSMICON);
    int cy = GetSystemMetrics(SM_CYSMICON);
    if (cx <= 0) cx = 16;
    if (cy <= 0) cy = 16;

    HICON hIcon = (HICON)LoadImageW(nullptr, icoPath.c_str(), IMAGE_ICON, cx, cy, LR_LOADFROMFILE);
    if (!hIcon) return nullptr;

    BITMAPINFO bmi{};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = cx;
    bmi.bmiHeader.biHeight = -cy;
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;

    void* pvBits = nullptr;
    HDC hdcScreen = GetDC(nullptr);
    HDC hdcMem = CreateCompatibleDC(hdcScreen);
    HBITMAP hBmp = CreateDIBSection(hdcScreen, &bmi, DIB_RGB_COLORS, &pvBits, nullptr, 0);
    if (hBmp && hdcMem) {
        HGDIOBJ oldBmp = SelectObject(hdcMem, hBmp);
        DrawIconEx(hdcMem, 0, 0, hIcon, cx, cy, 0, nullptr, DI_NORMAL);
        SelectObject(hdcMem, oldBmp);
    }
    if (hdcMem) DeleteDC(hdcMem);
    ReleaseDC(nullptr, hdcScreen);
    DestroyIcon(hIcon);
    return hBmp;
}

// ==================== COM Shell Extension Class ====================

class VafaSoftShellExt : public IShellExtInit, public IContextMenu {
public:
    VafaSoftShellExt() : m_cRef(1), m_hideMode1(false), m_hMenuBmp(nullptr) {
        InterlockedIncrement(&g_cDllRef);
    }

    ~VafaSoftShellExt() {
        if (m_hMenuBmp) DeleteObject(m_hMenuBmp);
        InterlockedDecrement(&g_cDllRef);
    }

    // IUnknown
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IShellExtInit)) {
            *ppv = static_cast<IShellExtInit*>(this);
        } else if (IsEqualIID(riid, IID_IContextMenu)) {
            *ppv = static_cast<IContextMenu*>(this);
        } else {
            *ppv = nullptr;
            return E_NOINTERFACE;
        }
        AddRef();
        return S_OK;
    }

    IFACEMETHODIMP_(ULONG) AddRef() override {
        return InterlockedIncrement(&m_cRef);
    }

    IFACEMETHODIMP_(ULONG) Release() override {
        ULONG cRef = InterlockedDecrement(&m_cRef);
        if (cRef == 0) delete this;
        return cRef;
    }

    // IShellExtInit
    IFACEMETHODIMP Initialize(PCIDLIST_ABSOLUTE, IDataObject* pdtobj, HKEY) override {
        if (!pdtobj) return E_INVALIDARG;
        m_files.clear();
        m_hideMode1 = false;

        FORMATETC fe = { CF_HDROP, nullptr, DVASPECT_CONTENT, -1, TYMED_HGLOBAL };
        STGMEDIUM stm{};
        if (FAILED(pdtobj->GetData(&fe, &stm))) return E_INVALIDARG;

        HDROP hDrop = (HDROP)GlobalLock(stm.hGlobal);
        if (hDrop) {
            UINT count = DragQueryFileW(hDrop, 0xFFFFFFFF, nullptr, 0);
            for (UINT i = 0; i < count; ++i) {
                UINT len = DragQueryFileW(hDrop, i, nullptr, 0);
                if (len > 0) {
                    std::wstring fp(len + 1, L'\0');
                    DragQueryFileW(hDrop, i, &fp[0], len + 1);
                    fp.resize(len);
                    if (IsSupportedImageFile(fp)) {
                        if (IsMode1BlockedForFile(fp)) {
                            m_hideMode1 = true;
                        }
                        m_files.push_back(std::move(fp));
                    }
                }
            }
            GlobalUnlock(stm.hGlobal);
        }
        ReleaseStgMedium(&stm);
        return m_files.empty() ? E_FAIL : S_OK;
    }

    // IContextMenu
    IFACEMETHODIMP QueryContextMenu(HMENU hmenu, UINT indexMenu, UINT idCmdFirst, UINT idCmdLast, UINT uFlags) override {
        if (uFlags & CMF_DEFAULTONLY) {
            return MAKE_HRESULT(SEVERITY_SUCCESS, 0, 0);
        }

        m_cfg = LoadMenuConfig();
        if (m_cfg.cmdPrefix.empty()) {
            return MAKE_HRESULT(SEVERITY_SUCCESS, 0, 0);
        }

        m_cmdMap.clear();
        HMENU hSub = CreatePopupMenu();
        if (!hSub) return E_OUTOFMEMORY;

        UINT nextId = idCmdFirst;
        UINT pos = 0;

        // 0: Open in GUI
        if (nextId <= idCmdLast) {
            InsertMenuW(hSub, pos++, MF_BYPOSITION | MF_STRING, nextId, m_cfg.openTitle.c_str());
            m_cmdMap.push_back(L"__OPEN__");
            ++nextId;
        }

        // Separator
        if (!m_cfg.profiles.empty()) {
            InsertMenuW(hSub, pos++, MF_BYPOSITION | MF_SEPARATOR, 0, nullptr);
        }

        // Profiles
        for (const auto& prof : m_cfg.profiles) {
            if (m_hideMode1 && prof.mode == 1) continue;
            if (nextId > idCmdLast) break;
            InsertMenuW(hSub, pos++, MF_BYPOSITION | MF_STRING, nextId, prof.title.c_str());
            m_cmdMap.push_back(prof.id);
            ++nextId;
        }

        if (m_hMenuBmp) {
            DeleteObject(m_hMenuBmp);
            m_hMenuBmp = nullptr;
        }
        m_hMenuBmp = CreateMenuBitmapFromIco(m_cfg.iconPath);

        MENUITEMINFOW mii{};
        mii.cbSize = sizeof(mii);
        mii.fMask = MIIM_ID | MIIM_FTYPE | MIIM_STRING | MIIM_SUBMENU | (m_hMenuBmp ? MIIM_BITMAP : 0);
        mii.fType = MFT_STRING;
        mii.wID = (nextId <= idCmdLast) ? nextId++ : idCmdFirst;
        mii.dwTypeData = &m_cfg.menuTitle[0];
        mii.hSubMenu = hSub;
        mii.hbmpItem = m_hMenuBmp;
        InsertMenuItemW(hmenu, indexMenu, TRUE, &mii);

        return MAKE_HRESULT(SEVERITY_SUCCESS, 0, (USHORT)(nextId - idCmdFirst));
    }

    IFACEMETHODIMP InvokeCommand(CMINVOKECOMMANDINFO* pici) override {
        if (!pici || m_files.empty() || m_cfg.cmdPrefix.empty()) return E_INVALIDARG;
        if (!IS_INTRESOURCE(pici->lpVerb)) return E_INVALIDARG;

        UINT offset = LOWORD(pici->lpVerb);
        if (offset >= m_cmdMap.size()) return E_INVALIDARG;

        const std::wstring& action = m_cmdMap[offset];
        std::wstring cmdLine = m_cfg.cmdPrefix;
        if (action == L"__OPEN__") {
            cmdLine += L" --open";
        } else {
            cmdLine += L" --profile \"" + action + L"\"";
        }

        for (const auto& fp : m_files) {
            if (cmdLine.size() + fp.size() + 4 >= 32000) break;
            cmdLine += L" \"" + fp + L"\"";
        }

        STARTUPINFOW si{};
        si.cb = sizeof(si);
        PROCESS_INFORMATION pi{};
        std::vector<wchar_t> mutableCmd(cmdLine.begin(), cmdLine.end());
        mutableCmd.push_back(L'\0');

        if (!CreateProcessW(nullptr, mutableCmd.data(), nullptr, nullptr, FALSE,
                            0, nullptr, nullptr, &si, &pi)) {
            return HRESULT_FROM_WIN32(GetLastError());
        }
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        return S_OK;
    }

    IFACEMETHODIMP GetCommandString(UINT_PTR idCmd, UINT uType, UINT*, CHAR* pszName, UINT cchMax) override {
        if (idCmd >= m_cmdMap.size() || !pszName || cchMax == 0) return E_INVALIDARG;
        if (uType == GCS_HELPTEXTW) {
            StringCchCopyW((LPWSTR)pszName, cchMax, m_cfg.menuTitle.c_str());
            return S_OK;
        }
        return E_NOTIMPL;
    }

private:
    LONG m_cRef;
    bool m_hideMode1;
    HBITMAP m_hMenuBmp;
    MenuConfig m_cfg;
    std::vector<std::wstring> m_files;
    std::vector<std::wstring> m_cmdMap;
};

// ==================== Class Factory & DLL Exports ====================

class VafaSoftClassFactory : public IClassFactory {
public:
    VafaSoftClassFactory() : m_cRef(1) { InterlockedIncrement(&g_cDllRef); }
    ~VafaSoftClassFactory() { InterlockedDecrement(&g_cDllRef); }

    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }

    IFACEMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&m_cRef); }
    IFACEMETHODIMP_(ULONG) Release() override {
        ULONG c = InterlockedDecrement(&m_cRef);
        if (c == 0) delete this;
        return c;
    }

    IFACEMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        VafaSoftShellExt* ext = new (std::nothrow) VafaSoftShellExt();
        if (!ext) return E_OUTOFMEMORY;
        HRESULT hr = ext->QueryInterface(riid, ppv);
        ext->Release();
        return hr;
    }

    IFACEMETHODIMP LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_cDllRef);
        else InterlockedDecrement(&g_cDllRef);
        return S_OK;
    }

private:
    LONG m_cRef;
};

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID) {
    if (ul_reason_for_call == DLL_PROCESS_ATTACH) {
        g_hInst = hModule;
        DisableThreadLibraryCalls(hModule);
    }
    return TRUE;
}

STDAPI DllCanUnloadNow() {
    return (g_cDllRef == 0) ? S_OK : S_FALSE;
}

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (!IsEqualCLSID(rclsid, CLSID_VafaSoftShellExt)) return CLASS_E_CLASSNOTAVAILABLE;
    VafaSoftClassFactory* factory = new (std::nothrow) VafaSoftClassFactory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}

STDAPI DllRegisterServer() {
    wchar_t dllPath[MAX_PATH]{};
    GetModuleFileNameW(g_hInst, dllPath, MAX_PATH);
    std::wstring clsidKey = std::wstring(L"Software\\Classes\\CLSID\\") + CLSID_STR + L"\\InprocServer32";
    HKEY hKey = nullptr;
    if (RegCreateKeyExW(HKEY_CURRENT_USER, clsidKey.c_str(), 0, nullptr, 0, KEY_WRITE, nullptr, &hKey, nullptr) != ERROR_SUCCESS) {
        return E_FAIL;
    }
    RegSetValueExW(hKey, nullptr, 0, REG_SZ, (const BYTE*)dllPath, (DWORD)((wcslen(dllPath) + 1) * sizeof(wchar_t)));
    const wchar_t* tm = L"Apartment";
    RegSetValueExW(hKey, L"ThreadingModel", 0, REG_SZ, (const BYTE*)tm, (DWORD)((wcslen(tm) + 1) * sizeof(wchar_t)));
    RegCloseKey(hKey);
    return S_OK;
}

STDAPI DllUnregisterServer() {
    std::wstring clsidKey = std::wstring(L"Software\\Classes\\CLSID\\") + CLSID_STR;
    SHDeleteKeyW(HKEY_CURRENT_USER, clsidKey.c_str());
    return S_OK;
}
