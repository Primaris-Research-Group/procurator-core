// PROCURATOR iCloud assets, Windows helper: the owner's real files, through ordinary Windows calls as an ordinary user.
// Every decision about a file is made on an open handle: its identity (volume and file id), its real path, its reparse tag, its
// size and time. A cloud placeholder is a legitimate reparse point and is accepted by its tag; a link or a junction never is.
using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Threading;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;

namespace Procurator.IcloudAssets
{
    static class Native
    {
        public const uint ReadAttributes = 0x80, ReadControl = 0x20000, GenericRead = 0x80000000;
        public const uint ShareRead = 1, ShareAll = 7, OpenExisting = 3;
        public const uint OpenReparsePoint = 0x00200000, BackupSemantics = 0x02000000, OpenNoRecall = 0x00100000, SequentialScan = 0x08000000, Overlapped = 0x40000000;
        public const uint AttrDirectory = 0x10, AttrReparse = 0x400, AttrOffline = 0x1000, AttrRecallOnOpen = 0x40000, AttrRecallOnData = 0x400000;
        public const int IoPending = unchecked((int)0x800703E5);

        [StructLayout(LayoutKind.Sequential)] public struct BasicInfo { public long Creation, Access, Write, Change; public uint Attributes; }
        [StructLayout(LayoutKind.Sequential)] public struct StandardInfo { public long Allocation, Size; public uint Links; public byte DeletePending, Directory; }
        [StructLayout(LayoutKind.Sequential)] public struct TagInfo { public uint Attributes, Tag; }
        [StructLayout(LayoutKind.Sequential)] public struct IdInfo { public ulong Volume, Low, High; }

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        public static extern SafeFileHandle CreateFileW(string name, uint access, uint share, IntPtr security, uint disposition, uint flags, IntPtr template);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetFileInformationByHandleEx(SafeFileHandle h, int kind, out BasicInfo info, uint size);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetFileInformationByHandleEx(SafeFileHandle h, int kind, out StandardInfo info, uint size);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetFileInformationByHandleEx(SafeFileHandle h, int kind, out TagInfo info, uint size);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetFileInformationByHandleEx(SafeFileHandle h, int kind, out IdInfo info, uint size);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        public static extern uint GetFinalPathNameByHandleW(SafeFileHandle h, StringBuilder path, uint size, uint flags);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool CancelIoEx(SafeFileHandle h, IntPtr overlapped);
        [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetOverlappedResult(SafeFileHandle h, IntPtr overlapped, out uint done, bool wait);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] public static extern bool CreateHardLinkW(string link, string existing, IntPtr security);
        // PHCM_EXPOSE_PLACEHOLDERS (2): this process sees placeholders as they are, whatever Windows chose for its name.
        [DllImport("ntdll.dll")] public static extern sbyte RtlSetProcessPlaceholderCompatibilityMode(sbyte mode);
        [DllImport("cldapi.dll")] public static extern int CfHydratePlaceholder(SafeFileHandle h, long offset, long length, int flags, IntPtr overlapped);

        public static bool CloudTag(uint tag) { return (tag & 0xFFFF0FFF) == 0x9000001A; }      // IO_REPARSE_TAG_CLOUD, _CLOUD_1 .. _CLOUD_F
    }

    /// <summary>What an open handle says about its file.</summary>
    class Info
    {
        public string Key, Path;
        public long Size, Write;
        public uint Attributes, Tag, Links;
        public bool Directory;

        public bool Plain { get { return (Attributes & Native.AttrReparse) == 0 || Native.CloudTag(Tag); } }
        public bool Local { get { return (Attributes & (Native.AttrOffline | Native.AttrRecallOnOpen | Native.AttrRecallOnData)) == 0; } }

        public static SafeFileHandle Open(string path, uint access, uint share, uint flags)
        {
            return Native.CreateFileW(@"\\?\" + path, access, share, IntPtr.Zero, Native.OpenExisting, flags, IntPtr.Zero);
        }

        public static Info Of(SafeFileHandle h)
        {
            Native.BasicInfo b; Native.StandardInfo s; Native.TagInfo t; Native.IdInfo i;
            if (h.IsInvalid
                || !Native.GetFileInformationByHandleEx(h, 0, out b, (uint)Marshal.SizeOf(typeof(Native.BasicInfo)))
                || !Native.GetFileInformationByHandleEx(h, 1, out s, (uint)Marshal.SizeOf(typeof(Native.StandardInfo)))
                || !Native.GetFileInformationByHandleEx(h, 9, out t, (uint)Marshal.SizeOf(typeof(Native.TagInfo)))
                || !Native.GetFileInformationByHandleEx(h, 18, out i, (uint)Marshal.SizeOf(typeof(Native.IdInfo)))) return null;
            StringBuilder p = new StringBuilder(32768);
            uint n = Native.GetFinalPathNameByHandleW(h, p, (uint)p.Capacity, 0);
            string path = n == 0 || n >= p.Capacity ? "" : p.ToString();
            if (!path.StartsWith(@"\\?\", StringComparison.Ordinal) || path.Length < 7 || path[5] != ':') return null;       // not a drive of this PC
            return new Info { Key = i.Volume.ToString("x16") + ":" + i.High.ToString("x16") + i.Low.ToString("x16"), Path = path.Substring(4), Size = s.Size, Write = b.Write,
                              Attributes = t.Attributes, Tag = t.Tag, Links = s.Links, Directory = s.Directory != 0 };
        }

        /// <summary>The thing at this path itself, never what it points to. Null when it is gone, is a link, or lies behind one.</summary>
        public static Info At(string path)
        {
            using (SafeFileHandle h = Open(path, Native.ReadAttributes, Native.ShareAll, Native.OpenReparsePoint | Native.BackupSemantics))
            {
                Info i = Of(h);
                return i != null && i.Plain && string.Equals(i.Path, path, StringComparison.OrdinalIgnoreCase) ? i : null;
            }
        }
    }

    public class WindowsStore : IStore
    {
        readonly bool registered;            // false only for the diagnostic's own temporary folder

        public WindowsStore() : this(true) { }
        internal WindowsStore(bool registered)
        {
            this.registered = registered;
            try { Native.RtlSetProcessPlaceholderCompatibilityMode(2); } catch (EntryPointNotFoundException) { }
        }

        // ---------------------------------------------------------------- who and which account

        public static bool Elevated()
        {
            using (WindowsIdentity me = WindowsIdentity.GetCurrent()) return new WindowsPrincipal(me).IsInRole(WindowsBuiltInRole.Administrator);
        }

        static string Sid() { using (WindowsIdentity me = WindowsIdentity.GetCurrent()) return me.User.Value; }

        static object Machine(string key, string name)
        {
            using (RegistryKey hive = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
            using (RegistryKey k = hive.OpenSubKey(key)) return k == null ? null : k.GetValue(name);
        }

        /// <summary>This Windows user on this PC, as a value that means nothing anywhere else.</summary>
        public string User(Pairing p)
        {
            string pc = Machine(@"SOFTWARE\Microsoft\Cryptography", "MachineGuid") as string;
            return string.IsNullOrEmpty(pc) ? null : p.Mac("user|" + Sid() + "|" + pc);
        }

        const string Manager = @"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\SyncRootManager";

        /// <summary>The folders iCloud for Windows registered with Windows for this user: registration id -> folder.</summary>
        public static Dictionary<string, string> SyncRoots()
        {
            Dictionary<string, string> found = new Dictionary<string, string>(StringComparer.Ordinal);
            string sid = Sid();
            using (RegistryKey hive = RegistryKey.OpenBaseKey(RegistryHive.LocalMachine, RegistryView.Registry64))
            using (RegistryKey m = hive.OpenSubKey(Manager))
            {
                if (m == null) return found;
                foreach (string id in m.GetSubKeyNames())
                {
                    if (id.IndexOf("icloud", StringComparison.OrdinalIgnoreCase) < 0) continue;
                    string folder = Machine(Manager + "\\" + id + @"\UserSyncRoots", sid) as string;
                    if (string.IsNullOrEmpty(folder)) continue;
                    Info i = Info.At(folder.TrimEnd('\\'));
                    if (i != null && i.Directory) found[id] = i.Path;
                }
            }
            return found;
        }

        public static string RegistrationOf(string path, Dictionary<string, string> roots)
        {
            string hit = null;
            foreach (KeyValuePair<string, string> r in roots)
                if (Under(path, r.Value))
                {
                    if (hit != null) return null;                    // two registrations claim it: ambiguous
                    hit = r.Key;
                }
            return hit;
        }

        static bool Under(string path, string root)
        {
            return string.Equals(path, root, StringComparison.OrdinalIgnoreCase) || path.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>The iCloud registrations the scope was paired on. Signing in to another account registers anew, and the value changes.</summary>
        public static string AccountOf(Pairing p, Dictionary<string, string> roots)
        {
            List<string> parts = new List<string>();
            foreach (string id in p.SyncRoots)
            {
                string folder;
                if (!roots.TryGetValue(id, out folder)) return null;
                parts.Add(id + "|" + folder.ToLowerInvariant());
            }
            parts.Sort(StringComparer.Ordinal);
            return parts.Count == 0 ? null : p.Mac("account|" + string.Join("|", parts.ToArray()));
        }

        public string Account(Pairing p)
        {
            if (!registered) return p.Account;
            string account = AccountOf(p, SyncRoots());
            if (account == null || p.DriveRoot == null) return account;
            Info root = Info.At(p.DriveRoot);
            return root != null && root.Directory && root.Key == p.DriveKey ? account : null;       // the folder was replaced
        }

        // ---------------------------------------------------------------- what is in the scope

        public string NameOf(string place) { return Path.GetFileName(place); }

        public IEnumerable<string> Places(Pairing p, string kind, Walk w)
        {
            if (kind == "photos")
            {
                foreach (string place in new List<string>(p.Photos.Keys)) { if (w.Spent()) yield break; yield return place; }
                yield break;
            }
            Stack<KeyValuePair<string, int>> todo = new Stack<KeyValuePair<string, int>>();
            todo.Push(new KeyValuePair<string, int>(p.DriveRoot, 0));
            while (todo.Count > 0)
            {
                KeyValuePair<string, int> d = todo.Pop();
                Info here = Info.At(d.Key);
                if (here == null || !here.Directory) continue;       // a link or a junction is not followed
                List<string> files = new List<string>();
                try
                {
                    foreach (FileSystemInfo x in new DirectoryInfo(d.Key).EnumerateFileSystemInfos())
                    {
                        if (w.Spent()) break;
                        if ((x.Attributes & FileAttributes.System) != 0) continue;
                        if ((x.Attributes & FileAttributes.Directory) == 0) files.Add(x.FullName);
                        else if (d.Value + 1 < Limits.MaxDepth) todo.Push(new KeyValuePair<string, int>(x.FullName, d.Value + 1));
                        else w.More = true;
                    }
                }
                catch (IOException) { w.More = true; }               // includes paths too long for this program
                catch (UnauthorizedAccessException) { w.More = true; }
                foreach (string f in files) yield return f;
                if (w.Seen > Limits.MaxWalk || DateTime.UtcNow > w.End) yield break;
            }
        }

        static bool InScope(Pairing p, string kind, string path)
        {
            return kind == "photos" ? p.Photos.ContainsKey(path) : p.DriveRoot != null && path.StartsWith(p.DriveRoot + "\\", StringComparison.OrdinalIgnoreCase);
        }

        public string KeyOf(Pairing p, string kind, string place)
        {
            Info i = InScope(p, kind, place) ? Info.At(place) : null;
            return i == null || i.Directory ? null : i.Key;
        }

        public Entry Inspect(Pairing p, string kind, string place)
        {
            Info i = InScope(p, kind, place) ? Info.At(place) : null;
            if (i == null || i.Directory) return null;
            return new Entry { Key = i.Key, Name = Path.GetFileName(i.Path), Size = i.Size, Write = i.Write, Local = i.Local,
                               Redirect = i.Links != 1,              // one file under two names: which one was meant is not known
                               Private = p.Private && OnlyMine(place) && NotShared(place, p.Folders) };
        }

        // ---------------------------------------------------------------- shared or unknown is not private

        /// <summary>No other person on this PC may read it: this user, Windows itself and the PC's administrators only.</summary>
        static bool OnlyMine(string path)
        {
            try
            {
                string me = Sid();
                foreach (FileSystemAccessRule r in new FileInfo(path).GetAccessControl(AccessControlSections.Access).GetAccessRules(true, true, typeof(SecurityIdentifier)))
                {
                    if (r.AccessControlType != AccessControlType.Allow || (r.FileSystemRights & FileSystemRights.ReadData) == 0) continue;
                    string who = r.IdentityReference.Value;
                    // S-1-15-*: app packages. Such a rule also needs the user's own access, so it lets no other person in.
                    if (who != me && who != "S-1-5-18" && who != "S-1-5-32-544" && who != "S-1-3-0" && who != "S-1-3-4" && !who.StartsWith("S-1-15-", StringComparison.Ordinal)) return false;
                }
                return true;
            }
            catch (Exception) { return false; }
        }

        /// <summary>Windows must say "not shared" of the file and of every folder above it, also above the chosen one, up to iCloud's own
        /// folder. No answer counts as shared.</summary>
        internal static bool NotShared(string path, List<string> folders)
        {
            try
            {
                string root = folders.Find(delegate(string f) { return Under(path, f); });
                if (root == null) return false;
                for (string at = path; at != null && Under(at, root); at = Path.GetDirectoryName(at))
                    if (SharedState(at) != false) return false;
                return true;
            }
            catch (Exception) { return false; }
        }

        static object Call(object target, string method, object argument)
        {
            return target == null ? null : target.GetType().InvokeMember(method, BindingFlags.InvokeMethod, null, target, new object[] { argument });
        }

        /// <summary>Windows' own properties System.IsShared and System.SharedWith: true, false, or null when Windows does not say.</summary>
        internal static bool? SharedState(string path)
        {
            object shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application", true));
            try
            {
                object item = Call(Call(shell, "NameSpace", Path.GetDirectoryName(path)), "ParseName", Path.GetFileName(path));
                object with = Call(item, "ExtendedProperty", "System.SharedWith"), shared = Call(item, "ExtendedProperty", "System.IsShared");
                Array many = with as Array;
                if (many != null ? many.Length > 0 : with != null && with.ToString().Length > 0) return true;
                return shared is bool ? (bool?)(bool)shared : null;
            }
            finally { Marshal.FinalReleaseComObject(shell); }
        }

        // ---------------------------------------------------------------- one item: download it, read it

        static bool Same(Info i, string place, Entry seen)
        {
            return i != null && !i.Directory && i.Plain && i.Links == 1 && i.Key == seen.Key && i.Size == seen.Size && i.Write == seen.Write
                && string.Equals(i.Path, place, StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>Asks Windows to have the provider download this one file. Bounded: the size was checked, and the wait ends.</summary>
        public void Hydrate(Pairing p, string kind, string place, Entry seen)
        {
            using (SafeFileHandle h = Info.Open(place, Native.ReadAttributes, Native.ShareAll, Native.OpenReparsePoint | Native.Overlapped))
            {
                Info i = Info.Of(h);
                if (!Same(i, place, seen)) throw new Refusal("stale");
                if (!Native.CloudTag(i.Tag)) throw new Refusal("not_local");         // no provider Windows could ask
                using (ManualResetEvent done = new ManualResetEvent(false))
                {
                    NativeOverlapped o = new NativeOverlapped();
                    o.EventHandle = done.SafeWaitHandle.DangerousGetHandle();
                    IntPtr mem = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(NativeOverlapped)));
                    bool free = true;
                    try
                    {
                        Marshal.StructureToPtr(o, mem, false);
                        int hr;
                        try { hr = Native.CfHydratePlaceholder(h, 0, -1, 0, mem); }
                        catch (DllNotFoundException) { throw new Refusal("not_local"); }
                        catch (EntryPointNotFoundException) { throw new Refusal("not_local"); }
                        if (hr == Native.IoPending)
                        {
                            uint n;
                            if (!done.WaitOne(Limits.HydrateSeconds * 1000))
                            {
                                Native.CancelIoEx(h, mem);
                                free = done.WaitOne(5000);           // Windows may still write here: then the few bytes are left alone
                                throw new Refusal("timeout");
                            }
                            if (!Native.GetOverlappedResult(h, mem, out n, false)) throw new Refusal("not_local");
                        }
                        else if (hr != 0) throw new Refusal("not_local");
                    }
                    finally { if (free) Marshal.FreeHGlobal(mem); }
                }
                if (!Same(Info.Of(h), place, seen)) throw new Refusal("stale");
            }
        }

        /// <summary>The file's bytes. Opened so that Windows downloads nothing and nobody writes meanwhile; the open file itself must be
        /// the one that was listed, before and after.</summary>
        public byte[] Read(Pairing p, string kind, string place, Entry seen)
        {
            DateTime end = DateTime.UtcNow.AddSeconds(Limits.ReadSeconds);
            if (seen.Size > Limits.MaxItem) throw new Refusal("too_large");
            using (SafeFileHandle h = Info.Open(place, Native.GenericRead, Native.ShareRead, Native.OpenNoRecall | Native.SequentialScan))
            {
                if (h.IsInvalid) throw new Refusal("busy");
                Info i = Info.Of(h);
                if (!Same(i, place, seen)) throw new Refusal("stale");
                if (!i.Local) throw new Refusal("not_local");
                byte[] data = new byte[seen.Size];
                using (FileStream s = new FileStream(h, FileAccess.Read, 65536, false))
                {
                    for (int n = 0; n < data.Length;)
                    {
                        if (DateTime.UtcNow > end) throw new Refusal("timeout");
                        int got = s.Read(data, n, Math.Min(262144, data.Length - n));
                        if (got <= 0) throw new Refusal("stale");
                        n += got;
                    }
                    if (s.ReadByte() != -1 || !Same(Info.Of(h), place, seen)) throw new Refusal("stale");
                }
                return data;
            }
        }
    }
}
