/// The link to Shikra on your computer: where it is, the one certificate it may show, and the pass it gave this phone.
///
/// Pairing uses a code the computer shows. Both sides prove that they know it, together with the certificate they see,
/// so nobody between them can pose as either. Afterwards the phone trusts that one certificate and no other.
library;

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:crypto/crypto.dart' as hashes;
import 'package:flutter/foundation.dart';
import 'package:pointycastle/key_derivators/api.dart';
import 'package:pointycastle/key_derivators/scrypt.dart';

/// Something the computer refused, or a reason it could not be reached, in words for the screen.
class Refused implements Exception {
  Refused(this.words, [this.code = 0]);
  final String words;
  final int code; // 0: it never answered
  @override
  String toString() => words;
}

/// What the picture on the computer holds, or what you typed instead.
class PairCode {
  PairCode({required this.addresses, required this.port, required this.code, this.mark = ''});
  final List<String> addresses;
  final int port;
  final String code;
  final String mark; // the certificate's fingerprint, only known from the picture

  static final _address = RegExp(r'^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$');

  static String tidy(String code) => code.toUpperCase().replaceAll(RegExp('[^A-Z0-9]'), '');

  static PairCode? read(String text) {
    final said = Uri.tryParse(text.trim());
    if (said == null || said.scheme != 'shikra' || said.host != 'pair') return null;
    final q = said.queryParameters, port = int.tryParse(q['p'] ?? '');
    final at = (q['a'] ?? '').split(',').where(_address.hasMatch).toList();
    final code = tidy(q['c'] ?? ''), mark = (q['f'] ?? '').toLowerCase();
    if (at.isEmpty || port == null || port < 1 || port > 65535 || code.length < 8 || !RegExp(r'^[0-9a-f]{64}$').hasMatch(mark)) return null;
    return PairCode(addresses: at, port: port, code: code, mark: mark);
  }

  static PairCode? typed(String address, String port, String code) {
    final at = address.trim(), door = int.tryParse(port.trim()), plain = tidy(code);
    if (!_address.hasMatch(at) || door == null || door < 1 || door > 65535 || plain.length != 12) return null;
    return PairCode(addresses: [at], port: door, code: plain);
  }
}

class Link {
  Link({required this.addresses, required this.port, required this.mark, required this.token, required this.computer});
  final List<String> addresses;
  final int port;
  final String mark, token, computer;

  Map<String, dynamic> toJson() => {'a': addresses, 'p': port, 'f': mark, 't': token, 'n': computer};
  static Link? fromJson(Object? j) {
    if (j is! Map || j['a'] is! List || j['p'] is! int || j['f'] is! String || j['t'] is! String) return null;
    return Link(addresses: [for (final a in j['a']) '$a'], port: j['p'], mark: j['f'], token: j['t'], computer: '${j['n'] ?? ''}');
  }

  Link at(List<String> addresses, {int? port}) => Link(addresses: addresses, port: port ?? this.port, mark: mark, token: token, computer: computer);
}

String fingerprint(Uint8List der) => hashes.sha256.convert(der).toString();

/// How long a quiet connection is kept. The computer keeps it for a minute, and the phone must let go first: a request sent into a closing one is lost.
Duration quiet = const Duration(seconds: 25);

/// A client that takes no certificate but the one with this fingerprint. Without one it takes any and says which, for typed codes.
HttpClient trusting(String mark, {void Function(String)? seen}) => HttpClient(context: SecurityContext(withTrustedRoots: false))
  ..connectionTimeout = const Duration(seconds: 5)
  ..idleTimeout = quiet
  ..badCertificateCallback = (cert, _, _) {
    final shown = fingerprint(cert.der);
    seen?.call(shown);
    return mark.isEmpty || shown == mark;
  };

Uint8List _stretch((String, String) codeAndSalt) {
  final (code, salt) = codeAndSalt;
  final salted = Uint8List.fromList([for (var i = 0; i + 1 < salt.length; i += 2) int.parse(salt.substring(i, i + 2), radix: 16)]);
  return (Scrypt()..init(ScryptParameters(16384, 8, 1, 32, salted))).process(Uint8List.fromList(utf8.encode(PairCode.tidy(code))));
}

String proof(Uint8List key, String who, String nonce, String mark) => hashes.Hmac(hashes.sha256, key).convert(utf8.encode('$who|$nonce|$mark')).toString();

Future<(int, dynamic)> ask(HttpClient http, String method, Uri to, {Object? body, String? token, Duration wait = const Duration(seconds: 20)}) async {
  final request = await http.openUrl(method, to);
  if (token != null) request.headers.set(HttpHeaders.authorizationHeader, 'Bearer $token');
  if (body != null) {
    request.headers.contentType = ContentType.json;
    request.add(utf8.encode(jsonEncode(body)));
  }
  final answer = await request.close().timeout(wait);
  final text = await answer.transform(utf8.decoder).join().timeout(wait);
  dynamic said;
  try {
    said = jsonDecode(text);
  } on FormatException {
    said = null;
  }
  return (answer.statusCode, said);
}

const nobody = 'No answer from your computer. Is Shikra open there, with the phone link switched on, and are both on the same network?';

/// Pairs this phone. Throws [Refused] with words that say what to do.
Future<Link> pair(PairCode code, String name) async {
  var impostor = false;
  for (final address in code.addresses) {
    var shown = '';
    final http = trusting(code.mark, seen: (m) => shown = m);
    try {
      final base = Uri(scheme: 'https', host: address, port: code.port);
      final (_, hello) = await ask(http, 'GET', base.resolve('/hello'), wait: const Duration(seconds: 6));
      if (hello is! Map || hello['app'] != 'shikra') continue;
      if (hello['pairing'] != true) throw Refused('That code has run out. Ask Shikra on your computer for a new one.');
      final key = await compute(_stretch, (code.code, '${hello['salt']}'));
      final random = Random.secure(), nonce = [for (var i = 0; i < 32; i++) random.nextInt(256).toRadixString(16).padLeft(2, '0')].join();
      final (status, said) = await ask(http, 'POST', base.resolve('/pair'), body: {'nonce': nonce, 'proof': proof(key, 'phone', nonce, shown), 'name': name});
      if (status != 200 || said is! Map) throw Refused(said is Map && said['detail'] is String ? said['detail'] : 'Your computer did not accept this phone.', status);
      if (said['proof'] != proof(key, 'computer', nonce, shown)) throw Refused('Another device answered instead of your computer. Nothing was paired.');
      return Link(addresses: [address, ...code.addresses.where((a) => a != address)], port: code.port, mark: shown, token: '${said['token']}', computer: '${said['computer']}');
    } on HandshakeException catch (e) {
      debugPrint('$address: $e');
      impostor = impostor || (code.mark.isNotEmpty && shown.isNotEmpty && shown != code.mark);
    } on IOException catch (e) {
      debugPrint('$address: $e');
      continue; // this address leads nowhere from here: try the next
    } on TimeoutException catch (e) {
      debugPrint('$address: $e');
      continue;
    } finally {
      http.close(force: true);
    }
  }
  throw Refused(impostor ? 'Another device answered instead of your computer. Nothing was paired.' : nobody);
}
