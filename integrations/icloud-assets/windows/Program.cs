// PROCURATOR iCloud assets, Windows helper: the commands. An ordinary program of one Windows user: no service, no port, no
// administrator rights (it refuses to run with them), nothing started at sign-in. The browser worker starts "serve" when it needs it.
using System;
using System.Collections.Generic;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace Procurator.IcloudAssets
{
    /// <summary>The pairing on disk, encrypted by Windows for this user (DPAPI). Unreadable means unpaired.</summary>
    static class PairingFile
    {
        static readonly byte[] Purpose = Encoding.ASCII.GetBytes("procurator-icloud-assets-pairing-1");
        public static string Folder { get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"PROCURATOR\icloud-assets"); } }
        static string Name { get { return Path.Combine(Folder, "pairing.bin"); } }

        public static Pairing Load()
        {
            try
            {
                byte[] raw = ProtectedData.Unprotect(File.ReadAllBytes(Name), Purpose, DataProtectionScope.CurrentUser);
                return Engine.Json().Deserialize<Pairing>(Encoding.UTF8.GetString(raw));
            }
            catch (Exception) { return null; }
        }

        public static void Save(Pairing p)
        {
            Directory.CreateDirectory(Folder);
            byte[] raw = ProtectedData.Protect(Encoding.UTF8.GetBytes(Engine.Json().Serialize(p)), Purpose, DataProtectionScope.CurrentUser);
            string tmp = Name + ".new";
            File.WriteAllBytes(tmp, raw);
            if (File.Exists(Name)) File.Replace(tmp, Name, null); else File.Move(tmp, Name);
        }

        public static void Delete() { if (File.Exists(Name)) File.Delete(Name); }
    }

    static class Program
    {
        static readonly bool Es = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "es";
        static string T(string en, string es) { return Es ? es : en; }
        static void Say(string en, string es) { Console.WriteLine("  " + T(en, es)); }
        static int Stop(string en, string es) { Console.WriteLine(T("  STOPPED: ", "  DETENIDO: ") + T(en, es)); return 1; }

        [STAThread]
        static int Main(string[] args)
        {
            string word = args.Length > 0 ? args[0] : "";
            if (word == "serve-synthetic" && args.Length == 1)
            {
                new Engine(new SyntheticStore(), SyntheticStore.Paired).Serve(Console.OpenStandardInput(), Console.OpenStandardOutput());
                return 0;
            }
            if (word == "diagnose" && args.Length == 1) return Diagnose();
            if (word == "disable" && args.Length == 1) return Switch(false);         // taking access away always works
            if (word == "revoke" && args.Length == 1) return Revoke();
            if (WindowsStore.Elevated())
                return Stop("This window has administrator rights. Run it as your normal Windows user.", "Esta ventana tiene permisos de administrador. Ejecútelo con su usuario normal de Windows.");
            if (word == "serve" && args.Length == 1)
            {
                new Engine(new WindowsStore(), PairingFile.Load).Serve(Console.OpenStandardInput(), Console.OpenStandardOutput());
                return 0;
            }
            if (word == "status" && args.Length == 1) return Status();
            if (word == "enable" && args.Length == 1) return Switch(true);
            if (word == "pair") return Pair(args);
            Console.WriteLine("procurator-icloud-assets  pair --pc NAME --model MODEL [--drive] [--photos] | status | disable | enable | revoke | diagnose");
            return 2;
        }

        // ---------------------------------------------------------------- the owner, at this PC

        static int Pair(string[] args)
        {
            string pc = null, model = null;
            bool drive = false, photos = false;
            for (int i = 1; i < args.Length; i++)
            {
                if (args[i] == "--drive") drive = true;
                else if (args[i] == "--photos") photos = true;
                else if (args[i] == "--pc" && i + 1 < args.Length) pc = args[++i];
                else if (args[i] == "--model" && i + 1 < args.Length) model = args[++i];
                else return Stop("Unknown option: " + args[i], "Opción desconocida: " + args[i]);
            }
            if (pc == null || !Regex.IsMatch(pc, "^[a-z0-9-]{1,20}\\z") || model == null || !Regex.IsMatch(model, "^[A-Za-z0-9._:/-]{2,64}\\z"))
                return Stop("Give the PC's name on your server and the model that may read these files: --pc NAME --model MODEL",
                            "Indique el nombre de la PC en su servidor y el modelo que puede leer estos archivos: --pc NOMBRE --model MODELO");
            if (!drive && !photos) return Stop("Choose --drive, --photos or both.", "Elija --drive, --photos o ambos.");
            Dictionary<string, string> roots = WindowsStore.SyncRoots();
            if (roots.Count == 0)
                return Stop("iCloud for Windows has no folder registered for this Windows user. Turn on iCloud Drive or Photos in the iCloud app first.",
                            "iCloud para Windows no tiene ninguna carpeta registrada para este usuario. Active primero iCloud Drive o Fotos en la aplicación de iCloud.");
            Pairing old = PairingFile.Load(), p = new Pairing { Pc = pc, Model = model, Enabled = true };
            byte[] secret = new byte[32];
            using (RandomNumberGenerator g = RandomNumberGenerator.Create()) g.GetBytes(secret);
            p.Secret = Convert.ToBase64String(secret);
            // The scope version only grows, also when the old pairing is gone: seconds since 2025 as its floor.
            p.Epoch = Math.Max(old == null ? 1 : old.Epoch + 1, (int)(DateTime.UtcNow - new DateTime(2025, 1, 1, 0, 0, 0, DateTimeKind.Utc)).TotalSeconds);

            if (drive)
            {
                Say("Choose ONE iCloud Drive folder in the window that opens. Only what is inside it can be found or read.",
                    "Elija UNA carpeta de iCloud Drive en la ventana que se abre. Solo se podrá buscar y leer lo que está dentro.");
                using (FolderBrowserDialog d = new FolderBrowserDialog())
                {
                    d.ShowNewFolderButton = false;
                    foreach (string r in roots.Values) { d.SelectedPath = r; break; }
                    if (d.ShowDialog() != DialogResult.OK) return Stop("Nothing was chosen. Nothing changed.", "No se eligió nada. No cambió nada.");
                    Info i = Info.At(d.SelectedPath.TrimEnd('\\'));
                    string id = i == null || !i.Directory ? null : WindowsStore.RegistrationOf(i.Path, roots);
                    if (id == null) return Stop("That is not a folder inside iCloud, or it is a link.", "Esa no es una carpeta dentro de iCloud, o es un enlace.");
                    p.DriveRoot = i.Path; p.DriveKey = i.Key; p.SyncRoots.Add(id); p.Folders.Add(roots[id]);
                    if (!WindowsStore.NotShared(i.Path, p.Folders))
                        return Stop("Windows says this folder, or one above it, is shared, or cannot say. Nothing changed.", "Windows indica que esta carpeta, o una superior, está compartida, o no puede saberlo. No cambió nada.");
                }
            }
            if (photos)
            {
                Say("Pick the photos (up to 200) in the window that opens. No other photo is ever listed.",
                    "Elija las fotos (hasta 200) en la ventana que se abre. Ninguna otra foto se mostrará nunca.");
                using (OpenFileDialog d = new OpenFileDialog())
                {
                    d.Multiselect = true; d.DereferenceLinks = false; d.CheckFileExists = true;
                    d.Filter = T("Photos", "Fotos") + "|*.jpg;*.jpeg;*.png;*.heic;*.heif";
                    if (d.ShowDialog() != DialogResult.OK) return Stop("Nothing was chosen. Nothing changed.", "No se eligió nada. No cambió nada.");
                    if (d.FileNames.Length > Limits.MaxPhotos) return Stop("More than 200 photos. Pick fewer.", "Más de 200 fotos. Elija menos.");
                    foreach (string f in d.FileNames)
                    {
                        Info i = Info.At(f);
                        string id = i == null || i.Directory || i.Links != 1 ? null : WindowsStore.RegistrationOf(i.Path, roots);
                        if (id == null) return Stop("One of the files is not inside iCloud, or is a link. Nothing changed.", "Uno de los archivos no está dentro de iCloud, o es un enlace. No cambió nada.");
                        p.Photos[i.Path] = i.Key;
                        if (!p.SyncRoots.Contains(id)) { p.SyncRoots.Add(id); p.Folders.Add(roots[id]); }
                    }
                }
            }
            Say("Is everything you chose yours alone, shared with nobody in iCloud? Type PRIVATE to confirm.",
                "¿Todo lo que eligió es solo suyo, sin compartir con nadie en iCloud? Escriba PRIVADO para confirmar.");
            string answer = (Console.ReadLine() ?? "").Trim();
            if (answer != "PRIVATE" && answer != "PRIVADO") return Stop("Not confirmed. Nothing changed.", "Sin confirmar. No cambió nada.");
            p.Private = true;
            WindowsStore store = new WindowsStore();
            p.User = store.User(p);
            p.Account = store.Account(p);
            if (p.User == null || p.Account == null) return Stop("Windows did not say who or which iCloud this is. Nothing changed.", "Windows no indicó quién es usted o cuál es este iCloud. No cambió nada.");
            PairingFile.Save(p);
            Say("Saved on this PC. Nothing can be read until you accept this PC on your server. Compare this code there:",
                "Guardado en esta PC. No se puede leer nada hasta que acepte esta PC en su servidor. Compare allí este código:");
            Console.WriteLine("\n      " + p.Code() + "\n");
            return 0;
        }

        static int Status()
        {
            Pairing p = PairingFile.Load();
            if (p == null || p.Secret == null) { Say("Not paired.", "Sin vincular."); return 0; }
            WindowsStore s = new WindowsStore();
            bool same = s.User(p) == p.User && s.Account(p) == p.Account;
            Say(p.Enabled ? "On." : "Off.", p.Enabled ? "Activado." : "Desactivado.");
            Say("PC " + p.Pc + ", model " + p.Model + ", scope version " + p.Epoch, "PC " + p.Pc + ", modelo " + p.Model + ", versión del alcance " + p.Epoch);
            Say("Drive folder: " + (p.DriveRoot ?? "none") + ". Photos picked: " + p.Photos.Count, "Carpeta de Drive: " + (p.DriveRoot ?? "ninguna") + ". Fotos elegidas: " + p.Photos.Count);
            Say("Code " + p.Code(), "Código " + p.Code());
            if (!same) Say("The Windows user, the iCloud account or the folder changed since: every request is refused. Pair again.",
                           "El usuario de Windows, la cuenta de iCloud o la carpeta cambiaron: se rechaza toda solicitud. Vuelva a vincular.");
            return same ? 0 : 1;
        }

        static int Switch(bool on)
        {
            Pairing p = PairingFile.Load();
            if (p == null || p.Secret == null) { Say("Not paired.", "Sin vincular."); return on ? 1 : 0; }
            p.Enabled = on;
            PairingFile.Save(p);
            Say(on ? "On." : "Off. Every request is refused from now on, also one in progress.", on ? "Activado." : "Desactivado. Desde ahora se rechaza toda solicitud, también una en curso.");
            return 0;
        }

        static int Revoke()
        {
            PairingFile.Delete();
            Say("Revoked. The folder, the photos and their references are forgotten here; your files were not touched. What was already imported on your server stays there.",
                "Revocado. La carpeta, las fotos y sus referencias se olvidaron aquí; sus archivos no se tocaron. Lo que ya se importó en su servidor sigue allí.");
            return 0;
        }

        // ---------------------------------------------------------------- the synthetic diagnostic

        static int failures;
        static void Check(string what, bool ok) { Console.WriteLine((ok ? "  PASS  " : "  FAIL  ") + what); if (!ok) failures++; }

        static Dictionary<string, object> Ask(Engine e, Dictionary<string, object> bind, string op, params object[] more)
        {
            Dictionary<string, object> f = new Dictionary<string, object>();
            f["v"] = 1; f["id"] = "0123456789abcdef"; f["op"] = op;
            if (bind != null) f["bind"] = bind;
            for (int i = 0; i < more.Length; i += 2) f[(string)more[i]] = more[i + 1];
            return e.Handle(f);
        }

        static string Word(Dictionary<string, object> r) { return (bool)r["ok"] ? "ok" : (string)r["error"]; }

        static Dictionary<string, object> Named(Dictionary<string, object> r, string name)
        {
            if (Word(r) == "ok") foreach (object x in (List<object>)r["rows"]) if ((string)((Dictionary<string, object>)x)["name"] == name) return (Dictionary<string, object>)x;
            return null;
        }

        static int Diagnose()
        {
            Console.WriteLine(T("  Synthetic items only: your iCloud files are not opened or listed.", "  Solo elementos de prueba: no se abren ni se listan sus archivos de iCloud."));
            SyntheticStore s = new SyntheticStore();
            Pairing p = SyntheticStore.Paired();
            Engine e = new Engine(s, delegate { return p; });
            Dictionary<string, object> h = Ask(e, null, "hello"), bind = (Dictionary<string, object>)h["bind"];
            string drive = p.Root("drive"), photos = p.Root("photos");
            Dictionary<string, object> all = Ask(e, bind, "list", "kind", "drive", "root", drive, "query", "synthetic");
            Dictionary<string, object> note = Named(all, "Synthetic note.txt"), cloud = Named(all, "Synthetic cloud.txt"), huge = Named(all, "Synthetic huge.bin");
            Check("the pairing code is the one the server computes", p.Code() == "F577-A27B-182E-7909");       // the same vector as in Core's tests
            Check("the scope is searched by name", note != null && cloud != null);
            Check("shared and redirected items are left out", Named(all, "Synthetic shared.txt") == null && Named(all, "Synthetic link.txt") == null && (int)all["hidden"] == 2);
            Dictionary<string, object> set = Ask(e, bind, "list", "kind", "photos", "root", photos, "query", "");
            Check("only picked photos are listed", ((List<object>)set["rows"]).Count == 1 && Named(set, "Synthetic picked.png") != null);
            Check("a name is not a reference", Word(Ask(e, bind, "open", "kind", "drive", "root", drive, "item", "Synthetic note.txt", "rev", "1")) == "denied");
            Dictionary<string, object> open = Ask(e, bind, "open", "kind", "drive", "root", drive, "item", note["id"], "rev", note["rev"]);
            Dictionary<string, object> part = Word(open) == "ok" ? Ask(e, bind, "chunk", "transfer", open["transfer"], "seq", 0) : open;
            Check("one item is transferred", Word(part) == "ok" && Encoding.UTF8.GetString(Convert.FromBase64String((string)part["data"])) == "a synthetic note");
            Check("an item in the cloud is not downloaded by itself", Word(Ask(e, bind, "open", "kind", "drive", "root", drive, "item", cloud["id"], "rev", cloud["rev"])) == "not_local");
            Check("it is downloaded when asked for", (bool)Named(Ask(e, bind, "hydrate", "kind", "drive", "root", drive, "item", cloud["id"], "rev", cloud["rev"]), "Synthetic cloud.txt")["local"]);
            Check("an item over 25 MB is refused", Word(Ask(e, bind, "open", "kind", "drive", "root", drive, "item", huge["id"], "rev", huge["rev"])) == "too_large");
            s.Edit("drive/Synthetic note.txt");
            Check("a changed item is stale", Word(Ask(e, bind, "open", "kind", "drive", "root", drive, "item", note["id"], "rev", note["rev"])) == "stale");
            s.OtherAccount = true;
            Check("another iCloud account is refused", Word(Ask(e, bind, "list", "kind", "drive", "root", drive, "query", "synthetic")) == "mismatch");
            s.OtherAccount = false; p.Enabled = false;
            Check("switched off means refused", Word(Ask(e, bind, "list", "kind", "drive", "root", drive, "query", "synthetic")) == "off");
            Check("cloud placeholders are told from links", Native.CloudTag(0x9000001A) && Native.CloudTag(0x9000601A) && !Native.CloudTag(0xA000000C) && !Native.CloudTag(0xA0000003));
            if (Environment.OSVersion.Platform == PlatformID.Win32NT) Files();
            Console.WriteLine(failures == 0 ? T("  All good.", "  Todo bien.") : T("  Some checks failed.", "  Algunas comprobaciones fallaron."));
            return failures == 0 ? 0 : 1;
        }

        /// <summary>The Windows calls themselves, on two files this makes in its own folder and removes again.</summary>
        static void Files()
        {
            string dir = Path.Combine(PairingFile.Folder, "diagnostic-" + Guid.NewGuid().ToString("N"));
            try
            {
                Directory.CreateDirectory(dir);
                string one = Path.Combine(dir, "one.txt"), two = Path.Combine(dir, "two.txt"), twin = Path.Combine(dir, "twin.txt");
                File.WriteAllText(one, "one"); File.WriteAllText(two, "two");
                Info root = Info.At(dir);
                Check("Windows gives a file's identity and real path", root != null && Info.At(one) != null);
                if (root == null) return;
                Pairing p = SyntheticStore.Paired();
                p.Photos.Clear(); p.DriveRoot = root.Path; p.DriveKey = root.Key; p.Folders.Add(root.Path);
                WindowsStore s = new WindowsStore(false);
                List<string> found = new List<string>(s.Places(p, "drive", new Walk()));
                Check("the folder is walked", found.Count == 2);
                Entry a = s.Inspect(p, "drive", Path.Combine(root.Path, "one.txt"));
                Check("Windows says whether an item is shared", WindowsStore.SharedState(one) == false);
                Check("a private file reads as private", a != null && a.Private && a.Local && !a.Redirect);
                Check("a file is read through its handle", a != null && Encoding.UTF8.GetString(s.Read(p, "drive", Path.Combine(root.Path, "one.txt"), a)) == "one");
                Check("nothing outside the folder is looked at", s.Inspect(p, "drive", Environment.SystemDirectory + "\\kernel32.dll") == null);
                Check("a file with two names is refused", Native.CreateHardLinkW(twin, two, IntPtr.Zero) && s.Inspect(p, "drive", Path.Combine(root.Path, "two.txt")).Redirect);
                File.AppendAllText(one, "!");
                string word = "ok";
                try { s.Read(p, "drive", Path.Combine(root.Path, "one.txt"), a); } catch (Refusal r) { word = r.Word; }
                Check("a file that changed is refused", word == "stale");
            }
            catch (Exception x) { Check("the Windows checks ran (" + x.GetType().Name + ")", false); }
            finally
            {
                foreach (string f in new string[] { "one.txt", "two.txt", "twin.txt" }) try { File.Delete(Path.Combine(dir, f)); } catch (Exception) { }
                try { Directory.Delete(dir); } catch (Exception) { }
            }
        }
    }
}
