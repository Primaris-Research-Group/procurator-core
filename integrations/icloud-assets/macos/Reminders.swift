// PROCURATOR iCloud assets, Mac companion: everything that is ever said to EventKit. reminders.py starts this app, once per request, as
//   /usr/bin/open -W -n -g -j "PROCURATOR Reminders.app" --args REQUEST ANSWER       two private files: one JSON request, one JSON answer
// and install-reminders.sh runs its date checks, which use no reminder and need no permission, as
//   ".../Contents/MacOS/PROCURATOR Reminders" check
// The eight commands below are all there are. A request brings values, never a command or a name of a program. Nothing here deletes, moves
// or shares, touches a calendar event, or answers with a reminder of a list that is shared or not plainly private.
// Built for this Mac by install-reminders.sh (macOS 14 or later: full access to Reminders is a permission of its own since then).
import AppKit
import CoreLocation
import CryptoKit
import EventKit
import Foundation

typealias JSON = [String: Any]

struct Refusal: Error {
    let word: String
    init(_ word: String) { self.word = word }
}

/// Once a write was sent, no other word is true but "unknown".
final class Sent { var yes = false }

final class Box<T> { var value: T?; init() {} }

func orNull(_ v: Any?) -> Any { return v ?? NSNull() }

// ---------------------------------------------------------------- due dates

func gregorian(_ zone: TimeZone) -> Calendar {
    var c = Calendar(identifier: .gregorian)
    c.locale = Locale(identifier: "en_US_POSIX")
    c.timeZone = zone
    return c
}

func clock(_ calendar: Calendar, _ at: Date) -> DateComponents {
    return calendar.dateComponents([.year, .month, .day, .hour, .minute, .second], from: at)
}

func sameClock(_ a: DateComponents, _ b: DateComponents) -> Bool {
    return a.year == b.year && a.month == b.month && a.day == b.day && a.hour == b.hour && a.minute == b.minute && a.second == b.second
}

/// The zone's offset, in seconds, when its clocks first show this time; nil when they never do.
func offset(_ wall: DateComponents, _ zone: TimeZone) -> Int? {
    let calendar = gregorian(zone)
    let w = DateComponents(year: wall.year, month: wall.month, day: wall.day, hour: wall.hour ?? 0, minute: wall.minute ?? 0, second: wall.second ?? 0)
    guard var at = calendar.date(from: w), sameClock(clock(calendar, at), w) else { return nil }
    for back in [1800.0, 3600.0, 7200.0] {
        let earlier = at.addingTimeInterval(-back)
        if sameClock(clock(calendar, earlier), w) {
            at = earlier
            break
        }
    }
    return zone.secondsFromGMT(for: at)
}

func numbers(_ s: String, _ separator: Character) throws -> [Int] {
    let words = s.split(separator: separator, omittingEmptySubsequences: false), n = words.compactMap { Int($0) }
    guard words.count == 3, n.count == 3 else { throw Refusal("denied") }
    return n
}

/// What a request asks for, checked against this Mac's own time zones: nil, a day, or a clock time in a zone with the offset it says.
func dueFrom(_ v: Any?) throws -> DateComponents? {
    if v is NSNull { return nil }
    guard let d = v as? JSON, let day = d["day"] as? String else { throw Refusal("denied") }
    let ymd = try numbers(day, "-")
    var c = DateComponents(year: ymd[0], month: ymd[1], day: ymd[2])
    if d["time"] is NSNull {
        guard d["zone"] is NSNull, d["offset"] is NSNull, let utc = TimeZone(secondsFromGMT: 0), offset(c, utc) != nil else { throw Refusal("denied") }
        c.calendar = Calendar(identifier: .gregorian)
        return c                                             // no hour: EventKit's form of a day without a time
    }
    guard let time = d["time"] as? String, let name = d["zone"] as? String, let said = d["offset"] as? Int,
          let zone = TimeZone(identifier: name), zone.identifier == name else { throw Refusal("denied") }
    let hms = try numbers(time, ":")
    c.hour = hms[0]
    c.minute = hms[1]
    c.second = hms[2]
    guard hms[2] == 0, offset(c, zone) == said else { throw Refusal("denied") }
    c.calendar = gregorian(zone)
    c.timeZone = zone
    return c
}

func dueTold(_ c: DateComponents?) -> Any {
    guard let c = c, let y = c.year, let m = c.month, let d = c.day else { return NSNull() }
    let day = String(format: "%04d-%02d-%02d", y, m, d)
    guard let h = c.hour else { return ["day": day, "time": NSNull(), "zone": NSNull(), "offset": NSNull()] as JSON }
    let time = String(format: "%02d:%02d:%02d", h, c.minute ?? 0, c.second ?? 0)
    return ["day": day, "time": time, "zone": orNull(c.timeZone?.identifier), "offset": orNull(c.timeZone.flatMap { offset(c, $0) })] as JSON
}

// ---------------------------------------------------------------- lists

let sharingKey = "sharingStatus"

/// EventKit has no documented word for a shared list. This asks for an undocumented one, only when the object says it has it. Without a
/// plain 0 the list counts as shared.
func isShared(_ c: EKCalendar) -> Bool {
    guard c.responds(to: NSSelectorFromString(sharingKey)), let n = c.value(forKey: sharingKey) as? NSNumber else { return true }
    return n.intValue != 0 || c.isSubscribed
}

func isICloud(_ s: EKSource) -> Bool { return s.sourceType == .calDAV && s.title == "iCloud" }

func when(_ d: Date?) -> Any { return orNull(d.map { String($0.timeIntervalSince1970) }) }

final class Reminders {
    let store = EKEventStore()

    func allowed() throws {
        guard EKEventStore.authorizationStatus(for: .reminder) == .fullAccess else { throw Refusal("permission") }
    }

    /// The lists of the one bound account.
    func lists(_ source: String) throws -> [EKCalendar] {
        try allowed()
        let hits = store.sources.filter { $0.sourceIdentifier == source && isICloud($0) }
        guard hits.count == 1 else { throw Refusal("mismatch") }
        return store.calendars(for: .reminder).filter { $0.source?.sourceIdentifier == source }
    }

    func list(_ source: String, _ id: String) throws -> EKCalendar {
        let hits = try lists(source).filter { $0.calendarIdentifier == id }
        guard hits.count == 1, !isShared(hits[0]) else { throw Refusal("denied") }
        return hits[0]
    }

    func reminders(_ of: [EKCalendar]) throws -> [EKReminder] {
        if of.isEmpty { return [] }                          // none is not "all"
        let done = DispatchSemaphore(value: 0), box = Box<[EKReminder]>()
        store.fetchReminders(matching: store.predicateForReminders(in: of)) { found in
            box.value = found
            done.signal()
        }
        guard done.wait(timeout: .now() + 20) == .success else { throw Refusal("timeout") }
        guard let all = box.value else { throw Refusal("failed") }
        guard all.count <= 5000 else { throw Refusal("too_large") }
        return all
    }

    func one(_ source: String, _ listID: String, _ id: String) throws -> EKReminder {
        let place = try list(source, listID)
        let hits = try reminders([place]).filter { $0.calendarItemIdentifier == id }
        guard hits.count == 1 else { throw Refusal("denied") }
        return hits[0]
    }

    /// Everything EventKit shows of a reminder that a change could disturb, and one seal over it.
    func told(_ r: EKReminder) throws -> JSON {
        let alarms: [JSON] = (r.alarms ?? []).map { a in
            let place = a.structuredLocation
            var spot: String?
            if let at = place?.geoLocation?.coordinate { spot = "\(at.latitude),\(at.longitude)" }
            return ["at": when(a.absoluteDate), "before": String(a.relativeOffset), "near": a.proximity.rawValue, "place": orNull(place?.title),
                    "radius": orNull(place.map { String($0.radius) }), "where": orNull(spot)]
        }
        let rules: [String] = (r.recurrenceRules ?? []).map { x in
            "\(x.frequency.rawValue) \(x.interval) \(x.recurrenceEnd?.occurrenceCount ?? 0) \(x.recurrenceEnd?.endDate?.timeIntervalSince1970 ?? 0)"
        }
        var out: JSON = [:]
        out["id"] = r.calendarItemIdentifier
        out["list"] = r.calendar.calendarIdentifier
        out["title"] = r.title ?? ""
        out["notes"] = r.notes ?? ""
        out["due"] = dueTold(r.dueDateComponents)
        out["start"] = dueTold(r.startDateComponents)
        out["completed"] = r.isCompleted
        out["completed_at"] = when(r.completionDate)
        out["created"] = when(r.creationDate)
        out["modified"] = when(r.lastModifiedDate)
        out["priority"] = r.priority
        out["url"] = orNull(r.url?.absoluteString)
        out["location"] = orNull(r.location)
        out["recurring"] = r.hasRecurrenceRules
        out["rules"] = rules
        out["alarms"] = alarms
        out["shared"] = isShared(r.calendar)
        let bytes = try JSONSerialization.data(withJSONObject: out, options: [.sortedKeys])
        out["seal"] = SHA256.hash(data: bytes).map { String(format: "%02x", $0) }.joined()
        return out
    }

    /// Save once, then look again through a store that has not seen the change.
    func save(_ r: EKReminder, _ source: String, _ listID: String, _ before: Int, _ sent: Sent) throws -> JSON {
        guard Int(Date().timeIntervalSince1970) <= before else { throw Refusal("timeout") }
        sent.yes = true
        try store.save(r, commit: true)
        let fresh = Reminders()
        return try fresh.told(try fresh.one(source, listID, r.calendarItemIdentifier))
    }
}

// ---------------------------------------------------------------- the commands

func text(_ q: JSON, _ k: String) throws -> String {
    guard let v = q[k] as? String, !v.isEmpty else { throw Refusal("denied") }
    return v
}

func row(_ c: EKCalendar) -> JSON { return ["id": c.calendarIdentifier, "name": c.title, "shared": isShared(c)] }

func accounts() throws -> JSON {                             // for pairing at the Mac: the only command that makes macOS ask
    let me = Reminders(), done = DispatchSemaphore(value: 0)
    me.store.requestFullAccessToReminders { _, _ in done.signal() }
    guard done.wait(timeout: .now() + 150) == .success else { throw Refusal("timeout") }
    try me.allowed()
    let now = Reminders()                                    // a store made before the permission may not see the lists
    let all = now.store.calendars(for: .reminder)
    let sources: [JSON] = now.store.sources.filter { isICloud($0) }.map { s in
        ["id": s.sourceIdentifier, "lists": all.filter { $0.source?.sourceIdentifier == s.sourceIdentifier }.map { row($0) }]
    }
    let known = !all.isEmpty && all.allSatisfy { $0.responds(to: NSSelectorFromString(sharingKey)) }
    return ["sharing": known, "sources": sources]
}

func answer(_ q: JSON, _ sent: Sent) throws -> Any {
    let cmd = try text(q, "cmd")
    if cmd == "accounts" { return try accounts() }
    let source = try text(q, "source"), me = Reminders()
    if cmd == "lists" || cmd == "items" {
        guard let wanted = q["lists"] as? [String] else { throw Refusal("denied") }
        let here = try me.lists(source).filter { wanted.contains($0.calendarIdentifier) }
        if cmd == "lists" { return here.map { row($0) } }
        let open = here.filter { !isShared($0) }, ids = open.map { $0.calendarIdentifier }
        let rows = try me.reminders(open).map { try me.told($0) }
        return ["rows": rows, "closed": wanted.filter { !ids.contains($0) }] as JSON
    }
    guard let before = q["before"] as? Int else { throw Refusal("denied") }
    let listID = try text(q, "list"), list = try me.list(source, listID)
    guard list.allowsContentModifications, !list.isImmutable else { throw Refusal("denied") }
    if cmd == "create" {
        let title = try text(q, "title"), due = try dueFrom(q["due"])
        let r = EKReminder(eventStore: me.store)
        r.calendar = list
        r.title = title
        r.dueDateComponents = due
        return try me.save(r, source, listID, before, sent)
    }
    let id = try text(q, "id"), seal = try text(q, "seal")
    let r = try me.one(source, listID, id), now = try me.told(r)
    guard now["seal"] as? String == seal else { throw Refusal("stale") }
    guard !r.hasRecurrenceRules else { throw Refusal("unsafe") }
    switch cmd {
    case "edit":
        r.title = try text(q, "title")
    case "reschedule":
        guard let due = try dueFrom(q["due"]) else { throw Refusal("denied") }
        r.dueDateComponents = due
    case "complete":
        r.isCompleted = true
    case "reopen":
        r.isCompleted = false
    default:
        throw Refusal("denied")
    }
    return try me.save(r, source, listID, before, sent)
}

func serve(_ request: String, _ reply: String) {
    let sent = Sent()
    var out: JSON
    do {
        let raw = try Data(contentsOf: URL(fileURLWithPath: request))
        guard let q = try JSONSerialization.jsonObject(with: raw) as? JSON else { throw Refusal("denied") }
        if q["cmd"] as? String != "accounts" {               // whatever hangs, this does not stay
            DispatchQueue.global().asyncAfter(deadline: .now() + 35) { exit(3) }
        }
        let got = try answer(q, sent)
        out = ["ok": true, "out": got]
    } catch {
        out = ["ok": false, "error": sent.yes ? "unknown" : ((error as? Refusal)?.word ?? "failed")]
    }
    if let bytes = try? JSONSerialization.data(withJSONObject: out) { try? bytes.write(to: URL(fileURLWithPath: reply), options: .atomic) }
}

// ---------------------------------------------------------------- the date checks

func check() -> Bool {
    func due(_ day: String, _ time: String?, _ zone: String?, _ offset: Int?) -> JSON {
        return ["day": day, "time": orNull(time), "zone": orNull(zone), "offset": orNull(offset)]
    }
    let ny = "America/New_York", howe = "Australia/Lord_Howe"
    let good = [due("2027-01-11", nil, nil, nil), due("2027-01-11", "09:00:00", ny, -18000), due("2027-07-12", "09:00:00", ny, -14400),
                due("2027-11-07", "01:30:00", ny, -14400), due("2027-04-04", "01:45:00", howe, 39600), due("2027-01-11", "09:00:00", "Asia/Kolkata", 19800)]
    let bad = [due("2027-02-30", nil, nil, nil), due("2027-01-11", nil, ny, -18000), due("2027-03-14", "02:30:00", ny, -18000),
               due("2027-03-14", "02:30:00", ny, -14400), due("2027-11-07", "01:30:00", ny, -18000), due("2027-01-11", "09:00:00", ny, -14400),
               due("2027-01-11", "24:00:00", ny, -18000), due("2027-01-11", "09:00:30", ny, -18000), due("2027-04-04", "01:45:00", howe, 37800),
               due("2027-01-11", "09:00:00", "Nowhere/None", 0)]
    var ok = true
    for d in good {
        let back = (try? dueFrom(d)).map { dueTold($0) } as? JSON
        if back == nil || !NSDictionary(dictionary: back ?? [:]).isEqual(to: d) {
            ok = false
            print("  FAIL  taken and told alike: \(d)")
        }
    }
    for d in bad {
        var refused = false
        do { _ = try dueFrom(d) } catch { refused = true }
        if !refused {
            ok = false
            print("  FAIL  refused: \(d)")
        }
    }
    if ok { print("  PASS  days, clock times, skipped and repeated hours") }
    return ok
}

final class Program: NSObject, NSApplicationDelegate {
    func applicationDidFinishLaunching(_ n: Notification) {
        let paths = Array(CommandLine.arguments.dropFirst())
        DispatchQueue.global(qos: .userInitiated).async {
            if paths.count == 2 { serve(paths[0], paths[1]) }
            exit(0)
        }
    }
}

if Array(CommandLine.arguments.dropFirst()) == ["check"] { exit(check() ? 0 : 1) }
let program = Program()
NSApplication.shared.delegate = program
NSApplication.shared.setActivationPolicy(.accessory)
NSApplication.shared.run()
