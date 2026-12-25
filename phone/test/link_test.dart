// Pairs with the real server on this computer. It needs the project's Python: see test/server.py
import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:shikra/link.dart';
import 'package:shikra/shikra.dart';

final python = File('../.venv/Scripts/python.exe').existsSync() ? '../.venv/Scripts/python.exe' : (Platform.environment['SHIKRA_PYTHON'] ?? '');

void main() {
  test('a scanned picture is read, and nothing that only looks like one', () {
    final mark = 'ab' * 32;
    final code = PairCode.read('shikra://pair?a=10.0.0.5,192.168.1.7&p=8841&c=ABCDEFGH2345&f=$mark')!;
    expect(code.addresses, ['10.0.0.5', '192.168.1.7']);
    expect((code.port, code.code, code.mark), (8841, 'ABCDEFGH2345', mark));
    for (final bad in ['https://pair?a=10.0.0.5&p=8841&c=ABCDEFGH2345&f=$mark', 'shikra://pair?a=10.0.0.5&p=99999&c=ABCDEFGH2345&f=$mark', 'shikra://pair?a=10.0.0.5&p=8841&c=ABCDEFGH2345&f=12', 'shikra://pair?a=&p=8841&c=ABCDEFGH2345&f=$mark', 'shikra://pair?a=evil/path&p=8841&c=ABCDEFGH2345&f=$mark', 'WIFI:S:home;;', '']) {
      expect(PairCode.read(bad), isNull, reason: bad);
    }
  });

  test('a typed code may have dashes, spaces and small letters', () {
    expect(PairCode.typed(' 10.0.2.2 ', '8841', 'abcd-efgh 2345')!.code, 'ABCDEFGH2345');
    expect(PairCode.typed('10.0.2.2', '8841', 'ABCD'), isNull);
    expect(PairCode.typed('', '8841', 'ABCDEFGH2345'), isNull);
    expect(PairCode.typed('10.0.2.2', 'x', 'ABCDEFGH2345'), isNull);
  });

  group('with the real server', skip: python.isEmpty ? 'no Python here' : null, () {
    late Process server;
    late Stream<Map> said;
    late Map first;
    setUpAll(() async {
      HttpOverrides.global = null;
      server = await Process.start(python, ['-X', 'utf8', 'test/server.py']);
      server.stderr.transform(utf8.decoder).listen(stderr.write);
      said = server.stdout.transform(utf8.decoder).transform(const LineSplitter()).map((l) => jsonDecode(l) as Map).asBroadcastStream();
      first = await said.first;
    });
    tearDownAll(() => server.kill());
    Future<Map> code([String line = 'code']) async {
      final next = said.first;
      server.stdin.writeln(line);
      return next;
    }

    Future<(int, dynamic)> state(Link link, {String? token, String? mark}) => ask(trusting(mark ?? link.mark), 'GET', Uri.parse('https://127.0.0.1:${link.port}/api/state'), token: token ?? link.token);

    test('the picture pairs, and the pass opens the door', () async {
      final made = await code();
      final shown = PairCode.read('${made['link']}')!;
      final link = await pair(PairCode(addresses: ['127.0.0.1'], port: shown.port, code: shown.code, mark: shown.mark), 'Test phone');
      expect(link.mark, first['mark']);
      final (status, body) = await state(link);
      expect(status, 200);
      expect(body['version'], isNotEmpty);
      expect((await state(link, token: 'wrong')).$1, 401);
      await expectLater(state(link, mark: '00' * 32), throwsA(isA<HandshakeException>()), reason: 'another certificate is refused');
      final again = Link.fromJson(jsonDecode(jsonEncode(link)))!;
      expect((await state(again)).$1, 200);
      final (gone, _) = await ask(trusting(link.mark), 'POST', Uri.parse('https://127.0.0.1:${link.port}/unpair'), token: link.token, body: {});
      expect((gone, (await state(link)).$1), (200, 401), reason: 'the phone can take itself off the list');
    });

    test('a typed code pairs too', () async {
      final made = await code();
      final link = await pair(PairCode.typed('127.0.0.1', '${made['port']}', '${made['code']}'.toLowerCase())!, 'Test phone');
      expect((await state(link)).$1, 200);
    });

    test('after a quiet while nothing is sent into a line the computer has closed', () async {
      final usual = quiet;
      addTearDown(() => quiet = usual);
      quiet = const Duration(seconds: 3); // this computer closes after five seconds instead of sixty
      final made = await code();
      final link = await pair(PairCode.typed('127.0.0.1', '${made['port']}', '${made['code']}')!, 'Test phone');
      final wire = Computer(link);
      expect((await wire.send('GET', '/api/state')).$1, 200);
      await Future<void>.delayed(const Duration(seconds: 6));
      final (status, said) = await wire.send('PUT', '/api/jobs/none/notes', body: {'notes': 'x'});
      expect((status, '${said['detail']}'.isNotEmpty), (404, true));
      wire.close();
    });

    test('Shikra may be closed and opened again on the computer', () async {
      final made = await code();
      final link = await pair(PairCode.typed('127.0.0.1', '${made['port']}', '${made['code']}')!, 'Test phone');
      final wire = Computer(link);
      expect((await wire.send('GET', '/api/state')).$1, 200);
      await code('again');
      expect((await wire.send('GET', '/api/state')).$1, 200, reason: 'the same app finds it again');
      wire.close();
    });

    test('a wrong code, a used one and another certificate are refused in plain words', () async {
      final made = await code();
      final port = '${made['port']}', good = '${made['code']}';
      Matcher says(String words) => throwsA(isA<Refused>().having((e) => e.words, 'words', contains(words)));
      await expectLater(pair(PairCode.typed('127.0.0.1', port, 'AAAABBBBCCCC')!, 'x'), says('not right'));
      await expectLater(pair(PairCode(addresses: ['127.0.0.1'], port: int.parse(port), code: PairCode.tidy(good), mark: '11' * 32), 'x'), says('Another device'));
      await pair(PairCode.typed('127.0.0.1', port, good)!, 'x');
      await expectLater(pair(PairCode.typed('127.0.0.1', port, good)!, 'x'), says('run out'));
      await expectLater(pair(PairCode.typed('127.0.0.1', '9', good)!, 'x'), says('No answer'));
    });
  });
}
