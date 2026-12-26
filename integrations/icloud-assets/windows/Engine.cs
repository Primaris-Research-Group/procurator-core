// PROCURATOR iCloud assets, Windows helper: what it answers and what it refuses. No Windows call is made in this file; files are
// reached only through IStore, so the same rules run on synthetic items (serve-synthetic, diagnose).
// C# 5: Windows' own .NET Framework compiler builds it (install.ps1).
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

namespace Procurator.IcloudAssets
{
    public static class Limits
    {
        public const int MaxRequest = 16 * 1024;
        public const int MaxReply = 1200 * 1024;
        public const int MaxChunk = 768 * 1024;
        public const int MaxItem = 25 * 1024 * 1024;
        public const int MaxRows = 50;
        public const int MaxWalk = 20000;
        public const int MaxDepth = 16;
        public const int MaxPhotos = 200;
        public const int WalkSeconds = 20;
        public const int HydrateSeconds = 45;
        public const int ReadSeconds = 40;
        public const int TransferIdleSeconds = 120;
        public const int TransferSeconds = 300;
    }

    /// <summary>A refusal: one fixed word, never a path, a name or a system message.</summary>
    public class Refusal : Exception
    {
        public readonly string Word;
        public Refusal(string word) : base(word) { Word = word; }
    }

    /// <summary>What the owner decided at this PC. Kept encrypted for this Windows user only (PairingFile).</summary>
    public class Pairing
    {
        public string Pc, Model, User, Account, Secret;
        public int Epoch;
        public bool Enabled, Private;                       // Private: the owner said, at this PC, that nothing in the scope is shared
        public string DriveRoot, DriveKey;                  // null: no Drive folder in the scope
        public List<string> SyncRoots = new List<string>(); // the iCloud registrations the account binding is made from
        public List<string> Folders = new List<string>();   // iCloud's own folders of those registrations
        public Dictionary<string, string> Photos = new Dictionary<string, string>();   // picked file -> its identity when picked

        public string Mac(string text)
        {
            using (HMACSHA256 h = new HMACSHA256(Convert.FromBase64String(Secret)))
                return Hex(h.ComputeHash(Encoding.UTF8.GetBytes(text))).Substring(0, 32);
        }

        public static string Hex(byte[] b)
        {
            StringBuilder s = new StringBuilder(b.Length * 2);
            foreach (byte x in b) s.Append(x.ToString("x2", CultureInfo.InvariantCulture));
            return s.ToString();
        }

        /// <summary>The opaque name of the Drive folder or of the photo set; it changes with every pairing (new secret, new epoch).</summary>
        public string Root(string kind)
        {
            if (kind == "drive") return DriveRoot == null ? null : Mac("root|drive|" + Epoch + "|" + DriveKey);
            if (kind != "photos" || Photos.Count == 0) return null;
            List<string> keys = new List<string>(Photos.Values);
            keys.Sort(StringComparer.Ordinal);
            return Mac("root|photos|" + Epoch + "|" + string.Join("|", keys.ToArray()));
        }

        /// <summary>The code both screens show: the same bytes as pairing_code() on the server.</summary>
        public string Code()
        {
            string e = Epoch.ToString(CultureInfo.InvariantCulture), d = Root("drive"), p = Root("photos");
            string text = "procurator-icloud-assets-pair|{\"bind\":{\"account\":\"" + Account + "\",\"epoch\":" + e + ",\"model\":\"" + Model + "\",\"pc\":\"" + Pc
                + "\",\"user\":\"" + User + "\"},\"scope\":{\"drive\":[" + (d == null ? "" : "\"" + d + "\"") + "],\"epoch\":" + e + ",\"photos\":[" + (p == null ? "" : "\"" + p + "\"") + "]}}";
            string h;
            using (SHA256 s = SHA256.Create()) h = Hex(s.ComputeHash(Encoding.UTF8.GetBytes(text))).Substring(0, 16).ToUpperInvariant();
            return h.Substring(0, 4) + "-" + h.Substring(4, 4) + "-" + h.Substring(8, 4) + "-" + h.Substring(12, 4);
        }
    }

    public class Entry
    {
        public string Key, Name;
        public long Size, Write;
        public bool Local, Private, Redirect;
    }

    /// <summary>How far one look through the scope may go, and whether it stopped early.</summary>
    public class Walk
    {
        public readonly DateTime End = DateTime.UtcNow.AddSeconds(Limits.WalkSeconds);
        public int Seen;
        public bool More;
        public bool Spent()
        {
            if (++Seen > Limits.MaxWalk || DateTime.UtcNow > End) More = true;
            return More;
        }
    }

    public interface IStore
    {
        string User(Pairing p);                                      // as this PC is now; null when it cannot be told
        string Account(Pairing p);
        IEnumerable<string> Places(Pairing p, string kind, Walk w);  // photos: only the picked ones
        string NameOf(string place);
        string KeyOf(Pairing p, string kind, string place);          // null: gone, not a plain file, or behind a redirect
        Entry Inspect(Pairing p, string kind, string place);
        void Hydrate(Pairing p, string kind, string place, Entry seen);
        byte[] Read(Pairing p, string kind, string place, Entry seen);
    }

    public class Engine
    {
        class Transfer { public string Id; public byte[] Data; public DateTime Used, Began; public int Epoch; }

        static readonly Regex Ref = new Regex("^[a-f0-9]{32}\\z"), FrameId = new Regex("^[a-f0-9]{16}\\z");
        readonly IStore store;
        readonly Func<Pairing> load;
        readonly Dictionary<string, string> places = new Dictionary<string, string>();   // kind|reference -> place, for this process only
        Transfer transfer;
        int epoch;

        public Engine(IStore store, Func<Pairing> load) { this.store = store; this.load = load; }

        static string Str(Dictionary<string, object> f, string k)
        {
            object v;
            return f.TryGetValue(k, out v) ? v as string : null;
        }

        static void Keys(Dictionary<string, object> f, params string[] want)
        {
            if (f.Count != want.Length + 3) throw new Refusal("denied");
            foreach (string k in want) if (!f.ContainsKey(k)) throw new Refusal("denied");
        }

        static Dictionary<string, object> Bind(Pairing p, string user, string account)
        {
            Dictionary<string, object> b = new Dictionary<string, object>();
            b["pc"] = p.Pc; b["user"] = user; b["account"] = account; b["epoch"] = p.Epoch; b["model"] = p.Model;
            return b;
        }

        public static Dictionary<string, object> Error(string id, string word)
        {
            Dictionary<string, object> r = new Dictionary<string, object>();
            r["v"] = 1; r["id"] = id; r["ok"] = false; r["error"] = word;
            return r;
        }

        public Dictionary<string, object> Handle(Dictionary<string, object> f)
        {
            string id = f == null ? null : Str(f, "id");
            if (id == null || !FrameId.IsMatch(id)) return Error("", "denied");
            try
            {
                object v;
                if (!f.TryGetValue("v", out v) || !(v is int) || (int)v != 1) throw new Refusal("denied");
                Dictionary<string, object> r = Answer(f, Str(f, "op"));
                r["v"] = 1; r["id"] = id; r["ok"] = true;
                return r;
            }
            catch (Refusal e) { return Error(id, e.Word); }
            catch (Exception) { return Error(id, "failed"); }
        }

        Dictionary<string, object> Answer(Dictionary<string, object> f, string op)
        {
            Pairing p = load();
            if (transfer != null && (p == null || !p.Enabled || p.Epoch != transfer.Epoch || DateTime.UtcNow > transfer.Used.AddSeconds(Limits.TransferIdleSeconds)
                || DateTime.UtcNow > transfer.Began.AddSeconds(Limits.TransferSeconds))) transfer = null;
            if (p == null) throw new Refusal("unpaired");
            if (p.Epoch != epoch) { places.Clear(); epoch = p.Epoch; }
            string user = store.User(p), account = store.Account(p);
            if (user == null || account == null) throw new Refusal("mismatch");
            if (op == "hello") { Keys(f); return Hello(p, user, account); }

            // Everything else names the binding it was allowed for. It must be this pairing, and still true of this PC right now.
            if (!p.Enabled) throw new Refusal("off");
            if (user != p.User || account != p.Account || !p.Private) throw new Refusal("mismatch");
            object got;
            Dictionary<string, object> bind = f.TryGetValue("bind", out got) ? got as Dictionary<string, object> : null, mine = Bind(p, user, account);
            if (bind == null || bind.Count != mine.Count) throw new Refusal("mismatch");
            foreach (KeyValuePair<string, object> x in mine)
                if (!bind.TryGetValue(x.Key, out got) || !x.Value.Equals(got)) throw new Refusal("mismatch");
            if (op == "chunk") { Keys(f, "bind", "transfer", "seq"); return Chunk(f); }
            if (op == "close")
            {
                Keys(f, "bind", "transfer");
                if (transfer != null && transfer.Id == Str(f, "transfer")) transfer = null;
                return new Dictionary<string, object>();
            }
            string kind = Str(f, "kind"), root = kind == "drive" || kind == "photos" ? p.Root(kind) : null;
            if (root == null || Str(f, "root") != root) throw new Refusal("denied");
            if (op == "list") { Keys(f, "bind", "kind", "root", "query"); return List(p, kind, Str(f, "query")); }
            string item = Str(f, "item");
            if (item == null || !Ref.IsMatch(item)) throw new Refusal("denied");
            if (op == "stat") { Keys(f, "bind", "kind", "root", "item"); return Stat(p, kind, item); }
            if (op != "hydrate" && op != "open") throw new Refusal("denied");
            Keys(f, "bind", "kind", "root", "item", "rev");

            Walk w = new Walk();
            string place = Resolve(p, kind, item, w);
            Entry e = place == null ? null : Offered(p, kind, place);
            if (e == null) throw new Refusal("denied");
            if (Revision(p, e) != Str(f, "rev")) throw new Refusal("stale");
            if (e.Size > Limits.MaxItem) throw new Refusal("too_large");
            if (op == "hydrate")
            {
                if (!e.Local) store.Hydrate(p, kind, place, e);
                return Stat(p, kind, item);
            }
            if (!e.Local) throw new Refusal("not_local");
            byte[] data = store.Read(p, kind, place, e);         // checked on the open file itself, before and after the read
            if (data == null || data.Length != e.Size) throw new Refusal("stale");
            Pairing now = load();
            Entry after = Offered(p, kind, place);
            if (now == null || !now.Enabled || now.Epoch != p.Epoch || store.Account(p) != p.Account) throw new Refusal("mismatch");
            if (after == null || Revision(p, after) != Revision(p, e)) throw new Refusal("stale");
            transfer = new Transfer { Id = Random(16), Data = data, Used = DateTime.UtcNow, Began = DateTime.UtcNow, Epoch = p.Epoch };
            Dictionary<string, object> r = new Dictionary<string, object>();
            r["transfer"] = transfer.Id; r["size"] = data.Length;
            using (SHA256 s = SHA256.Create()) r["sha256"] = Pairing.Hex(s.ComputeHash(data));
            return r;
        }

        static string Random(int bytes)
        {
            byte[] b = new byte[bytes];
            using (RandomNumberGenerator g = RandomNumberGenerator.Create()) g.GetBytes(b);
            return Pairing.Hex(b);
        }

        Dictionary<string, object> Hello(Pairing p, string user, string account)
        {
            Dictionary<string, object> r = new Dictionary<string, object>(), s = new Dictionary<string, object>();
            string d = p.Root("drive"), ph = p.Root("photos");
            s["drive"] = d == null ? new string[0] : new string[] { d };
            s["photos"] = ph == null ? new string[0] : new string[] { ph };
            s["epoch"] = p.Epoch;
            r["cap"] = "icloud-assets.v1"; r["max_chunk"] = Limits.MaxChunk; r["enabled"] = p.Enabled && p.Private; r["bind"] = Bind(p, user, account); r["scope"] = s;
            return r;
        }

        string Reference(Pairing p, string kind, string key) { return p.Mac("item|" + kind + "|" + p.Epoch + "|" + key); }

        static string Revision(Pairing p, Entry e)
        {
            return p.Mac("rev|" + e.Key + "|" + e.Size.ToString(CultureInfo.InvariantCulture) + "|" + e.Write.ToString(CultureInfo.InvariantCulture));
        }

        /// <summary>The entry when it may be offered at all: a picked photo is still the file that was picked; nothing redirected,
        /// shared or of unknown access. What fails is left out, not described.</summary>
        Entry Offered(Pairing p, string kind, string place)
        {
            Entry e = store.Inspect(p, kind, place);
            if (e == null || e.Redirect || !e.Private) return null;
            string picked;
            if (kind == "photos" && (!p.Photos.TryGetValue(place, out picked) || picked != e.Key)) return null;
            return e;
        }

        string Resolve(Pairing p, string kind, string item, Walk w)
        {
            string place, k = kind + "|" + item, key;
            if (places.TryGetValue(k, out place))
            {
                key = store.KeyOf(p, kind, place);
                if (key != null && Reference(p, kind, key) == item) return place;
                places.Remove(k);
            }
            foreach (string x in store.Places(p, kind, w))
            {
                key = store.KeyOf(p, kind, x);
                if (key != null && Reference(p, kind, key) == item) { places[k] = x; return x; }
            }
            return null;
        }

        Dictionary<string, object> Row(Pairing p, string kind, Entry e)
        {
            Dictionary<string, object> r = new Dictionary<string, object>();
            r["kind"] = kind; r["root"] = p.Root(kind); r["epoch"] = p.Epoch; r["id"] = Reference(p, kind, e.Key); r["rev"] = Revision(p, e);
            r["name"] = e.Name; r["size"] = e.Size; r["local"] = e.Local; r["private"] = e.Private; r["redirect"] = e.Redirect;
            return r;
        }

        static Dictionary<string, object> Rows(List<object> rows, bool more, int hidden)
        {
            Dictionary<string, object> r = new Dictionary<string, object>();
            r["rows"] = rows; r["truncated"] = more; r["hidden"] = hidden;
            return r;
        }

        Dictionary<string, object> List(Pairing p, string kind, string query)
        {
            if (query == null || query.Length > 100 || query != query.Trim() || (kind == "drive" && query.Length < 2)) throw new Refusal("denied");
            Walk w = new Walk();
            List<object> rows = new List<object>();
            int hidden = 0;
            foreach (string place in store.Places(p, kind, w))
            {
                if (CultureInfo.InvariantCulture.CompareInfo.IndexOf(store.NameOf(place), query, CompareOptions.IgnoreCase | CompareOptions.IgnoreNonSpace) < 0) continue;
                if (rows.Count == Limits.MaxRows) { w.More = true; break; }
                Entry e = Offered(p, kind, place);
                if (e == null) { hidden++; continue; }
                places[kind + "|" + Reference(p, kind, e.Key)] = place;
                rows.Add(Row(p, kind, e));
            }
            return Rows(rows, w.More, hidden);
        }

        Dictionary<string, object> Stat(Pairing p, string kind, string item)
        {
            Walk w = new Walk();
            List<object> rows = new List<object>();
            string place = Resolve(p, kind, item, w);
            Entry e = place == null ? null : Offered(p, kind, place);
            if (e != null && Reference(p, kind, e.Key) == item) rows.Add(Row(p, kind, e));
            return Rows(rows, w.More, 0);
        }

        Dictionary<string, object> Chunk(Dictionary<string, object> f)
        {
            object v;
            if (transfer == null || transfer.Id != Str(f, "transfer") || !f.TryGetValue("seq", out v) || !(v is int)) throw new Refusal("denied");
            long at = (long)(int)v * Limits.MaxChunk;
            if (at < 0 || at >= transfer.Data.Length) throw new Refusal("denied");
            transfer.Used = DateTime.UtcNow;
            Dictionary<string, object> r = new Dictionary<string, object>();
            r["seq"] = (int)v;
            r["data"] = Convert.ToBase64String(transfer.Data, (int)at, (int)Math.Min(Limits.MaxChunk, transfer.Data.Length - at));
            return r;
        }

        // ---------------------------------------------------------------- frames on the pipe: a 4-byte length, then UTF-8 JSON

        static bool Fill(Stream s, byte[] b)
        {
            for (int n = 0; n < b.Length;)
            {
                int got = s.Read(b, n, b.Length - n);
                if (got <= 0) return false;
                n += got;
            }
            return true;
        }

        public void Serve(Stream input, Stream output)
        {
            byte[] head = new byte[4];
            while (Fill(input, head))
            {
                long n = ((long)head[0] << 24) | ((long)head[1] << 16) | ((long)head[2] << 8) | head[3];
                if (n < 2 || n > Limits.MaxRequest) return;            // out of step: end, the worker starts a new helper
                byte[] body = new byte[n];
                if (!Fill(input, body)) return;
                Dictionary<string, object> f = null;
                try { f = Json().DeserializeObject(new UTF8Encoding(false, true).GetString(body)) as Dictionary<string, object>; }
                catch (Exception) { }
                byte[] reply = Encoding.UTF8.GetBytes(Json().Serialize(Handle(f)));
                if (reply.Length > Limits.MaxReply) reply = Encoding.UTF8.GetBytes(Json().Serialize(Error(f == null ? "" : Str(f, "id"), "failed")));
                output.Write(new byte[] { (byte)(reply.Length >> 24), (byte)(reply.Length >> 16), (byte)(reply.Length >> 8), (byte)reply.Length }, 0, 4);
                output.Write(reply, 0, reply.Length);
                output.Flush();
            }
        }

        public static JavaScriptSerializer Json()
        {
            JavaScriptSerializer j = new JavaScriptSerializer();
            j.MaxJsonLength = 2 * Limits.MaxReply;
            j.RecursionLimit = 8;
            return j;
        }
    }

    /// <summary>Items that exist only in memory: the whole protocol can be tried with nothing of the owner's involved.</summary>
    public class SyntheticStore : IStore
    {
        readonly Dictionary<string, Entry> items = new Dictionary<string, Entry>();
        readonly Dictionary<string, byte[]> bytes = new Dictionary<string, byte[]>();
        public bool OtherAccount;

        public SyntheticStore()
        {
            Add("drive/Synthetic note.txt", "a synthetic note", true, true, false);
            Add("drive/Synthetic cloud.txt", "downloaded on request", false, true, false);
            Add("drive/Synthetic shared.txt", "must never be offered", true, false, false);
            Add("drive/Synthetic link.txt", "must never be offered", true, true, true);
            Add("drive/Synthetic large.txt", new string('x', 2 * Limits.MaxChunk + 11), true, true, false);
            Add("drive/Synthetic huge.bin", "", true, true, false);
            items["drive/Synthetic huge.bin"].Size = Limits.MaxItem + 1L;
            Add("photos/Synthetic picked.png", "a picked photo", true, true, false);
            Add("photos/Synthetic other.png", "a photo nobody picked", true, true, false);
        }

        void Add(string place, string text, bool local, bool priv, bool redirect)
        {
            byte[] b = Encoding.UTF8.GetBytes(text);
            bytes[place] = b;
            items[place] = new Entry { Key = "synthetic:" + items.Count, Name = NameOf(place), Size = b.Length, Write = 1, Local = local, Private = priv, Redirect = redirect };
        }

        public void Edit(string place) { items[place].Write++; }

        public static Pairing Paired()
        {
            Pairing p = new Pairing { Pc = "synthetic", Model = "synthetic", Epoch = 1, Enabled = true, Private = true, DriveRoot = "drive", DriveKey = "synthetic" };
            p.Secret = Convert.ToBase64String(Encoding.ASCII.GetBytes("synthetic items, nothing secret."));
            p.Photos["photos/Synthetic picked.png"] = "synthetic:6";
            p.User = p.Mac("user"); p.Account = p.Mac("account");
            return p;
        }

        public string User(Pairing p) { return p.Mac("user"); }
        public string Account(Pairing p) { return p.Mac(OtherAccount ? "another account" : "account"); }
        public string NameOf(string place) { return place.Substring(place.IndexOf('/') + 1); }
        public string KeyOf(Pairing p, string kind, string place) { return items.ContainsKey(place) ? items[place].Key : null; }

        public IEnumerable<string> Places(Pairing p, string kind, Walk w)
        {
            foreach (string place in new List<string>(kind == "photos" ? (IEnumerable<string>)p.Photos.Keys : items.Keys))
                if (place.StartsWith(kind + "/", StringComparison.Ordinal)) yield return place;
        }

        public Entry Inspect(Pairing p, string kind, string place)
        {
            Entry e;
            if (!items.TryGetValue(place, out e)) return null;
            return new Entry { Key = e.Key, Name = e.Name, Size = e.Size, Write = e.Write, Local = e.Local, Private = e.Private, Redirect = e.Redirect };
        }

        public void Hydrate(Pairing p, string kind, string place, Entry seen) { items[place].Local = true; }
        public byte[] Read(Pairing p, string kind, string place, Entry seen) { return bytes[place]; }
    }
}
