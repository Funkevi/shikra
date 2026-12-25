/// Everything the pages share: the link to the computer, and how things stand there.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data' show BytesBuilder;

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart' show ThemeMode;
import 'package:flutter/widgets.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'link.dart';

typedef Json = Map<String, dynamic>;

extension Reading on Map {
  String s(String key) => '${this[key] ?? ''}';
  int n(String key) => (this[key] as num?)?.round() ?? 0;
  bool yes(String key) => this[key] == true;
  Json m(String key) => this[key] is Map ? Json.from(this[key]) : {};
  List<Json> maps(String key) => [for (final x in (this[key] as List? ?? const [])) Json.from(x)];
  List<String> words(String key) => [for (final x in (this[key] as List? ?? const [])) '$x'];
}

/// Where the pass is kept, and which colours you chose. The phone's own key store, except in tests.
abstract class Store {
  Future<String?> read(String key);
  Future<void> write(String key, String? text);
}

class Safe implements Store {
  static const _box = FlutterSecureStorage();
  @override
  Future<String?> read(String key) async {
    try {
      return await _box.read(key: key);
    } catch (_) {
      return null; // the phone lost the key, after a restore for one: pair again
    }
  }

  @override
  Future<void> write(String key, String? text) => text == null ? _box.delete(key: key) : _box.write(key: key, value: text);
}

/// What answers the pages: the computer, or a stand-in in tests.
abstract class Wire {
  Future<(int, dynamic)> send(String method, String path, {Object? body, Duration wait = const Duration(seconds: 20)});
  Future<Uint8List> bytes(String path);
  void close() {}
}

class Computer implements Wire {
  Computer(this.link) : _http = trusting(link.mark);
  Link link;
  final HttpClient _http;
  String _last = '';

  /// Opens a request at the address that worked last, or else at the next that answers. Nothing is sent before one does.
  Future<HttpClientRequest> _open(String method, String path) async {
    var other = false;
    for (final address in {if (_last.isNotEmpty) _last, ...link.addresses}) {
      try {
        final request = await _http.openUrl(method, Uri.parse('https://$address:${link.port}$path')).timeout(const Duration(seconds: 7));
        request.headers.set(HttpHeaders.authorizationHeader, 'Bearer ${link.token}');
        _last = address;
        return request;
      } on HandshakeException {
        other = true;
      } on IOException {
        continue;
      } on TimeoutException {
        continue;
      }
    }
    throw Refused(other ? 'Another device answers at your computer’s address. Shikra sent it nothing.' : nobody);
  }

  Future<HttpClientResponse> _ask(String method, String path, Object? body, Duration wait) async {
    for (var again = 0; ; again++) {
      final request = await _open(method, path);
      if (body != null) {
        request.headers.contentType = ContentType.json;
        request.add(utf8.encode(jsonEncode(body)));
      }
      try {
        return await request.close().timeout(wait);
      } on IOException {
        if (method == 'GET' && again == 0) continue; // a line that had been closed meanwhile. Only reading may be repeated.
        throw Refused(nobody);
      } on TimeoutException {
        throw Refused('Your computer takes too long to answer.');
      }
    }
  }

  @override
  Future<(int, dynamic)> send(String method, String path, {Object? body, Duration wait = const Duration(seconds: 20)}) async {
    final answer = await _ask(method, path, body, wait);
    try {
      final text = await answer.transform(utf8.decoder).join().timeout(wait);
      return (answer.statusCode, text.isEmpty ? null : jsonDecode(text));
    } on FormatException {
      return (answer.statusCode, null);
    } on IOException {
      throw Refused(nobody);
    } on TimeoutException {
      throw Refused('Your computer takes too long to answer.');
    }
  }

  @override
  Future<Uint8List> bytes(String path) async {
    final answer = await _ask('GET', path, null, const Duration(seconds: 30));
    if (answer.statusCode != 200) throw Refused('That picture is not there.', answer.statusCode);
    final out = BytesBuilder(copy: false);
    await for (final part in answer) {
      out.add(part);
    }
    return out.takeBytes();
  }

  @override
  void close() => _http.close(force: true);
}

class Shikra extends ChangeNotifier {
  Shikra({Store? store, Wire Function(Link)? wire}) : _store = store ?? Safe(), _wire = wire ?? Computer.new;
  final Store _store;
  final Wire Function(Link) _wire;
  Link? link;
  Wire? _to;
  bool started = false, unpaired = false;
  Json? now;
  String lost = '', _as = '';
  Timer? _timer;
  bool _awake = true, _asking = false;

  /// Light, dark, or whichever of them the phone has. It stays when the phone is unpaired.
  final look = ValueNotifier(ThemeMode.system);
  Future<void> wear(ThemeMode mode) {
    look.value = mode;
    return _store.write('look', mode.name);
  }

  Future<void> begin() async {
    final kept = await _store.read('link');
    look.value = ThemeMode.values.asNameMap()[await _store.read('look')] ?? ThemeMode.system;
    Link? found;
    try {
      found = kept == null ? null : Link.fromJson(jsonDecode(kept));
    } on FormatException {
      found = null;
    }
    started = true;
    if (found != null) _join(found);
    notifyListeners();
  }

  Future<void> use(Link paired) async {
    await _store.write('link', jsonEncode(paired));
    unpaired = false;
    _join(paired);
    notifyListeners();
  }

  void _join(Link to) {
    link = to;
    _to?.close();
    _to = _wire(to);
    now = null;
    _as = lost = '';
    poll();
    _whereabouts();
  }

  /// The computer may get another address one day, so its other names are remembered while it answers.
  Future<void> _whereabouts() async {
    try {
      final said = Json.from(await get('/where')), known = link!;
      final all = {...known.addresses, ...said.words('addresses'), if (said.s('computer').isNotEmpty) '${said.s('computer')}.local'}.take(8).toList();
      if (listEquals(all, known.addresses) || link != known) return;
      link = known.at(all);
      if (_to case final Computer c) c.link = link!;
      await _store.write('link', jsonEncode(link));
    } on Refused {
      return;
    }
  }

  Future<void> moved(String address, int port) async {
    final to = link!.at([address, ...link!.addresses.where((a) => a != address)], port: port);
    await _store.write('link', jsonEncode(to));
    _join(to);
    notifyListeners();
  }

  Future<void> forget() async {
    try {
      await _to?.send('POST', '/unpair', body: {}, wait: const Duration(seconds: 5));
    } on Refused {
      // it is off: this phone still stays on the computer's list, where it can be taken off
    }
    await _leave();
    notifyListeners();
  }

  Future<void> _leave() async {
    _timer?.cancel();
    _to?.close();
    _to = link = now = null;
    await _store.write('link', null);
  }

  Future<dynamic> call(String method, String path, [Object? body, Duration wait = const Duration(seconds: 20)]) async {
    final to = _to;
    if (to == null) throw Refused('This phone is not paired.');
    final (status, said) = await to.send(method, '/api$path', body: body, wait: wait);
    if (status == 200) return said;
    if (status == 401) {
      unpaired = true;
      await _leave();
      notifyListeners();
    }
    throw Refused(said is Map && said['detail'] is String ? said['detail'] : 'That did not work.', status);
  }

  Future<dynamic> get(String path) => call('GET', path);
  Future<dynamic> post(String path, [Object body = const {}, Duration wait = const Duration(seconds: 90)]) => call('POST', path, body, wait);
  Future<dynamic> put(String path, Object body) => call('PUT', path, body);
  Future<Uint8List> picture(String path) => _to?.bytes('/api$path') ?? Future.error(Refused('This phone is not paired.'));

  // ------------------------------------------------------------- how things stand, asked for again and again
  Json get engine => now?.m('engine') ?? {};
  Json task(String name) => now?.m('tasks').m(name) ?? {};
  bool running(String name) => task(name)['state'] == 'running';
  bool get busy => now != null && (engine['now'] != null || engine.maps('line').isNotEmpty || now!.m('tasks').values.any((t) => (t as Map)['state'] == 'running'));

  /// Changes whenever something finished that a page may want to show.
  String get beat {
    final n = now;
    if (n == null) return '';
    return jsonEncode([for (final t in n.m('tasks').values) [t['name'], t['finished_at'], t['name'] == 'prepare' ? t['done'] : 0], engine.m('now')['id'], [for (final o in engine.maps('open')) o['id']], n['applications']]);
  }

  Future<void> poll() async {
    _timer?.cancel();
    if (_to == null || _asking) return;
    _asking = true;
    final to = _to;
    try {
      final said = await get('/state');
      if (to != _to) return;
      final as = jsonEncode(said);
      final news = as != _as || lost.isNotEmpty;
      now = Json.from(said);
      _as = as;
      lost = '';
      if (news) notifyListeners();
    } on Refused catch (e) {
      if (_to != null && to == _to && lost != e.words) {
        lost = e.words;
        notifyListeners();
      }
    } finally {
      _asking = false;
      _timer?.cancel();
      if (_awake && _to != null) _timer = Timer(Duration(milliseconds: lost.isNotEmpty ? 5000 : busy ? 1000 : 4000), poll);
    }
  }

  /// Nothing is asked while the app is out of sight.
  void awake(bool yes) {
    _awake = yes;
    yes ? poll() : _timer?.cancel();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _to?.close();
    look.dispose();
    super.dispose();
  }
}

/// Hands [Shikra] to the pages, and tells them when something changed.
class Room extends InheritedNotifier<Shikra> {
  const Room({super.key, required Shikra shikra, required super.child}) : super(notifier: shikra);
  static Shikra of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<Room>()!.notifier!;
  static Shikra read(BuildContext context) => context.getInheritedWidgetOfExactType<Room>()!.notifier!;
}

// ------------------------------------------------------------------ words
String plural(int n, String one, [String? many]) => '$n ${n == 1 ? one : many ?? '${one}s'}';

String ago(String? iso) {
  final at = DateTime.tryParse(iso ?? '');
  if (at == null) return '';
  final m = DateTime.now().difference(at).inMinutes;
  if (m < 2) return 'just now';
  if (m < 60) return '$m min ago';
  if (m < 1440) return '${m ~/ 60} h ago';
  final d = (m / 1440).round();
  return d == 1 ? 'yesterday' : d < 60 ? '$d days ago' : '${(d / 30).round()} months ago';
}

String short(String? iso) {
  final at = DateTime.tryParse(iso ?? '');
  if (at == null) return '';
  final d = DateTime.now().difference(at).inMinutes / 1440;
  return d < 1 ? 'Today' : d < 30 ? '${d.round()}d' : '${(d / 30).round()}mo';
}

String when(String? iso) {
  final at = DateTime.tryParse(iso ?? '')?.toLocal();
  if (at == null) return '';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${at.day} ${months[at.month - 1]}, ${at.hour % 12 == 0 ? 12 : at.hour % 12}:${'${at.minute}'.padLeft(2, '0')} ${at.hour < 12 ? 'am' : 'pm'}';
}

String place(Json j) => '${j.s('company').isEmpty ? 'Company not named' : j.s('company')}, ${[j.s('location'), j.s('region'), 'place not named'].firstWhere((x) => x.isNotEmpty)}';
String cap(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);
