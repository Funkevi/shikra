// The pages with answers recorded from the demo: real postings, and an applicant who does not exist.
import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shikra/link.dart';
import 'package:shikra/main.dart';
import 'package:shikra/pages/job.dart';
import 'package:shikra/shikra.dart';
import 'package:shikra/theme.dart';
import 'package:shikra/widgets.dart';

dynamic data(String name) => jsonDecode(File('test/data/$name.json').readAsStringSync());
final png = base64Decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');

final tall = base64Decode('iVBORw0KGgoAAAANSUhEUgAAAAQAAAAoCAAAAAD89ATvAAAAEUlEQVR42mM8wcDAwMQw5AkAu4ABGJmTBIAAAAAASUVORK5CYII='); // four wide and forty high

class Memory implements Store {
  Memory(String? pass) : kept = {'link': pass};
  final Map<String, String?> kept;
  String? get text => kept['link'];
  @override
  Future<String?> read(String key) async => kept[key];
  @override
  Future<void> write(String key, String? text) async => kept[key] = text;
}

class Fake implements Wire {
  final asked = <(String, String, Object?)>[];
  int status = 200;
  bool off = false;
  Uint8List picture = png;
  Map<String, dynamic> now = data('state');
  Map<String, dynamic> job = data('job_waiting');
  List<dynamic> applications = data('applications'), questions = data('questions');

  @override
  Future<(int, dynamic)> send(String method, String path, {Object? body, Duration wait = Duration.zero}) async {
    if (off) throw Refused(nobody);
    if (status != 200) return (status, {'detail': 'This phone is not paired with Shikra.'});
    if (method != 'GET') asked.add((method, path, body));
    final p = Uri.parse(path).path.substring(4);
    if (method == 'POST' && p == '/send') return (200, {'asked': (body as Map)['ids'], 'refused': []});
    if (method == 'POST' && p == '/jobs/add') return '${(body as Map)['url']}'.contains('linkedin') ? (400, {'detail': 'Shikra does not read this site, because it forbids programs.'}) : (200, {'id': job['id'], 'new': true});
    if (method == 'PUT' && p.endsWith('/answers')) return (200, job['app']);
    if (method != 'GET') return (200, {'ok': true, 'ids': ['a'], 'left': 0});
    return (200, switch (p) { '/state' => now, '/jobs' => data('jobs'), '/questions' => questions, '/applications' => applications, '/setup' => data('setup'), '/projects' => data('projects'), '/where' => {'computer': 'DESK', 'addresses': ['10.0.0.9'], 'port': 8841}, _ when p.startsWith('/jobs/') => job, _ => throw 'nothing recorded for $p' });
  }

  @override
  Future<Uint8List> bytes(String path) async => picture;
  @override
  void close() {}
}

final pass = jsonEncode(Link(addresses: ['10.0.0.5'], port: 8841, mark: 'ab' * 32, token: 'secret', computer: 'DESK'));

void main() {
  late Fake wire;
  late Memory store;
  late Shikra shikra;

  Future<void> open(WidgetTester t, {Size size = const Size(360, 760), double words = 1, Brightness light = Brightness.light, String? kept}) async {
    t.view.physicalSize = size;
    t.view.devicePixelRatio = 1;
    t.platformDispatcher.textScaleFactorTestValue = words;
    t.platformDispatcher.platformBrightnessTestValue = light;
    addTearDown(t.view.reset);
    addTearDown(t.platformDispatcher.clearAllTestValues);
    wire = Fake();
    store = Memory(kept ?? pass);
    shikra = Shikra(store: store, wire: (_) => wire);
    await t.pumpWidget(App(shikra));
    await shikra.begin();
    await t.pump();
    await t.pump(const Duration(milliseconds: 50));
    addTearDown(shikra.dispose);
  }

  Future<void> settle(WidgetTester t) async {
    for (var i = 0; i < 6; i++) {
      await t.pump(const Duration(milliseconds: 120));
    }
  }

  Future<void> page(WidgetTester t, String name) async {
    await t.tap(find.descendant(of: find.byType(NavigationBar), matching: find.text(name)));
    await settle(t);
  }

  /// Texts that start with a small letter. Names and addresses may: iOS, eBPF, a repository.
  final names = RegExp(['iOS', 'eBPF', 'https?://', r'\S+@', for (final p in data('projects')['items']) RegExp.escape(p['name'])].join('|'));
  Set<String> small(WidgetTester t) => {
    for (final w in t.widgetList<RichText>(find.byType(RichText)))
      if (w.text.toPlainText().trim() case final words when words.startsWith(RegExp('[a-z]')) && !words.startsWith(names)) words,
  };

  Future<void> end(WidgetTester t) async {
    shikra.awake(false);
    await t.pumpWidget(const SizedBox());
    await t.pump(const Duration(seconds: 8));
  }

  for (final (size, words, light) in [(const Size(360, 640), 1.0, Brightness.light), (const Size(320, 640), 1.3, Brightness.dark), (const Size(840, 1100), 1.0, Brightness.light)]) {
    testWidgets('every page fits ${size.width.round()} wide with letters at $words, ${light.name}', (t) async {
      await open(t, size: size, words: words, light: light);
      expect(find.textContaining('Asha'), findsOneWidget);
      for (final name in ['Jobs', 'Questions', 'Applications']) {
        await page(t, name);
        expect(small(t), isEmpty, reason: name);
        await t.drag(find.byType(Scrollable).hitTestable().first, const Offset(0, -900));
        await settle(t);
      }
      for (final job in ['job_waiting', 'job_ready', 'job_new']) {
        wire.job = data(job);
        openJob(t.element(find.byType(Home)), 'x');
        await settle(t);
        for (final tab in ['Fit', 'CV and projects', 'Questions', 'Letter', 'Posting', 'Pictures']) {
          final at = find.descendant(of: find.byType(JobPage), matching: find.text(tab));
          if (at.evaluate().isEmpty) continue;
          await t.ensureVisible(at.first);
          await t.pump();
          await t.tap(at.first, warnIfMissed: false);
          await settle(t);
          expect(small(t), isEmpty, reason: '$job, $tab');
          await t.drag(find.descendant(of: find.byType(JobPage), matching: find.byType(CustomScrollView)), const Offset(0, -1600));
          await settle(t);
        }
        Navigator.of(t.element(find.byType(JobPage))).pop();
        await settle(t);
      }
      await t.tap(find.byTooltip('Settings'));
      await settle(t);
      expect(small(t), isEmpty, reason: 'Settings');
      await t.drag(find.byType(ListView).last, const Offset(0, -900));
      await settle(t);
      expect(small(t), isEmpty, reason: 'Settings, further down');
      expect(t.takeException(), isNull);
      await end(t);
    });
  }

  for (final n in [1, 2]) {
    testWidgets('every line of the first page starts with a capital, for $n', (t) async {
      await open(t, size: const Size(360, 1600));
      wire.now = {
        ...wire.now,
        'applications': {for (final k in (wire.now['applications'] as Map).keys) k: n},
        'engine': {...wire.now['engine'] as Map, 'open': [for (var i = 0; i < n; i++) {'id': i, 'title': 'Intern', 'company': 'Acme'}]},
        'missed': 'The last search could not read the open index, where most jobs come from.',
      };
      await shikra.poll();
      await settle(t);
      expect(find.textContaining(n == 1 ? 'Application stopped' : 'Applications stopped'), findsOneWidget);
      expect(find.text('May have gone through'), findsOneWidget);
      expect(small(t), isEmpty);
      await end(t);
    });
  }

  testWidgets('sending asks first, and sends only what is ticked', (t) async {
    await open(t);
    final ready = Map<String, dynamic>.from(wire.applications.firstWhere((a) => a['ready'] == true && a['way'] == 'send'));
    wire.applications = [ready, {...ready, 'id': 900, 'title': 'A second one'}];
    await page(t, 'Applications');
    expect(find.text('Send 2 applications'), findsOneWidget);
    await t.tap(find.bySemanticsLabel('Send A second one'));
    await t.pump();
    await t.tap(find.text('Send 1 application'));
    await settle(t);
    expect(wire.asked, isEmpty, reason: 'nothing is sent before the question is answered');
    await t.tap(find.text('Not yet'));
    await settle(t);
    expect(wire.asked, isEmpty);
    await t.tap(find.text('Send 1 application'));
    await settle(t);
    await t.tap(find.text('Send it'));
    await settle(t);
    expect(wire.asked.map((a) => (a.$1, a.$2, jsonEncode(a.$3))), [('POST', '/api/send', jsonEncode({'ids': [ready['id']]}))]);
    await end(t);
  });

  testWidgets('sending from the page of a job asks first too', (t) async {
    await open(t);
    wire.job = data('job_ready');
    openJob(t.element(find.byType(Home)), 'x');
    await settle(t);
    await t.tap(find.text('Send it'));
    await settle(t);
    expect(find.text('Send this application?'), findsOneWidget);
    expect(wire.asked, isEmpty);
    await t.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text('Send it')));
    await settle(t);
    expect(wire.asked.single.$2, endsWith('/go'));
    expect(wire.asked.single.$3, {'mode': 'send'});
    await end(t);
  });

  testWidgets('one that may have gone through is not offered again', (t) async {
    await open(t);
    final ready = Map<String, dynamic>.from(wire.applications.firstWhere((a) => a['ready'] == true && a['way'] == 'send'));
    wire.applications = [{...ready, 'state': 'unconfirmed', 'why': 'The site never said that it arrived.'}, {...ready, 'id': 901, 'state': 'filled', 'open': false}];
    await page(t, 'Applications');
    expect(find.text('May have gone through'), findsOneWidget);
    expect(find.text('Did you send this one?'), findsOneWidget);
    expect(find.textContaining('Send '), findsNothing);
    final job = data('job_ready');
    wire.job = {...job, 'app': {...job['app'] as Map, 'state': 'unconfirmed', 'why': 'The site never said that it arrived.'}};
    openJob(t.element(find.byType(Home)), 'x');
    await settle(t);
    expect(find.text('Send it'), findsNothing);
    expect(find.text('Fill it for me'), findsNothing);
    await t.tap(find.text('It was not sent'));
    await settle(t);
    expect(wire.asked.single.$2, endsWith('/mark'));
    expect(wire.asked.single.$3, {'state': 'prepared'});
    await end(t);
  });

  testWidgets('a picture opens at the form, and two taps bring it closer', (t) async {
    await open(t, size: const Size(400, 800));
    wire.picture = tall;
    wire.job = data('job_ready');
    ((wire.job['practice'] ?? wire.job['app']) as Map)['evidence'] = {'filled': 'filled-1', 'form_at': .5};
    openJob(t.element(find.byType(Home)), 'x');
    await settle(t);
    await t.ensureVisible(find.text('Pictures'));
    await t.tap(find.text('Pictures'), warnIfMissed: false);
    await settle(t);
    await t.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 200)));
    await settle(t);
    await t.ensureVisible(find.byType(Shot));
    await t.tap(find.byType(Shot));
    await settle(t);
    final view = find.byType(InteractiveViewer);
    double top() => t.widget<SingleChildScrollView>(find.descendant(of: view, matching: find.byType(SingleChildScrollView))).controller!.offset;
    expect(top(), 1900, reason: 'just above the middle of a picture of 400 by 4000');
    double times() => t.widget<InteractiveViewer>(view).transformationController!.value.getMaxScaleOnAxis();
    expect(times(), 1);
    for (final after in [2.4, 1.0]) {
      await t.tapAt(const Offset(200, 400));
      await t.pump(const Duration(milliseconds: 80));
      await t.tapAt(const Offset(200, 400));
      await settle(t);
      expect(times(), closeTo(after, .01));
    }
    await end(t);
  });

  testWidgets('an answer goes to the computer once, and only when it is saved', (t) async {
    await open(t);
    wire.questions = [
      {'key': 'k1', 'label': 'Can you work all ten weeks?', 'kind': 'yesno', 'options': ['Yes', 'No'], 'state': 'needs', 'value': '', 'source': '', 'help': '', 'own': false, 'asked': [{'app': 1, 'id': 'q', 'job': 'j', 'title': 'Intern', 'company': 'Acme'}]},
      {'key': 'k2', 'label': 'I agree to the terms', 'kind': 'tick', 'options': [], 'state': 'consent', 'value': '', 'source': '', 'help': '', 'own': true, 'asked': [{'app': 1, 'id': 'r', 'job': 'j', 'title': 'Intern', 'company': 'Acme'}]},
    ];
    await page(t, 'Questions');
    expect(t.widgetList<Pick>(find.byType(Pick)).every((p) => !p.on), isTrue, reason: 'nothing is chosen for you');
    await t.tap(find.text('Yes'));
    await settle(t);
    expect(wire.asked, isEmpty);
    await t.tap(find.text('Save').first);
    await settle(t);
    expect(wire.asked.map((a) => (a.$2, jsonEncode(a.$3))), [('/api/questions', jsonEncode({'key': 'k1', 'value': 'Yes'}))]);
    await end(t);
  });

  testWidgets('written answers are saved when you leave the box', (t) async {
    await open(t);
    openJob(t.element(find.byType(Home)), 'x');
    await settle(t);
    final tab = find.descendant(of: find.byType(JobPage), matching: find.text('Questions'));
    await t.ensureVisible(tab);
    await t.pump();
    await t.tap(tab);
    await settle(t);
    await t.scrollUntilVisible(find.byType(TextField).first, 200, scrollable: find.descendant(of: find.byType(JobPage), matching: find.byType(Scrollable)).first);
    await t.enterText(find.byType(TextField).first, 'I have run Linux since school.');
    await settle(t);
    expect(wire.asked, isEmpty);
    FocusManager.instance.primaryFocus!.unfocus();
    await settle(t);
    final (method, path, body) = wire.asked.single;
    expect((method, path.endsWith('/answers')), ('PUT', true));
    expect((body as Map)['answers'][0]['value'], 'I have run Linux since school.');
    await end(t);
  });

  testWidgets('a shared address is read by the computer, and a refusal is said in its words', (t) async {
    await open(t);
    await t.binding.defaultBinaryMessenger.handlePlatformMessage('shikra/shared', const StandardMethodCodec().encodeMethodCall(const MethodCall('shared', 'Intern at Acme https://www.linkedin.com/jobs/view/1')), (_) {});
    await settle(t);
    expect(find.text('https://www.linkedin.com/jobs/view/1'), findsOneWidget);
    await t.tap(find.text('Add job'));
    await settle(t);
    expect(find.textContaining('forbids programs'), findsOneWidget);
    await t.enterText(find.byType(TextField).last, 'https://jobs.lever.co/acme/1');
    await t.tap(find.text('Add job'));
    await settle(t);
    expect(find.byType(JobPage), findsOneWidget);
    await end(t);
  });

  testWidgets('a computer that is off is said so, and comes back by itself', (t) async {
    await open(t);
    wire.off = true;
    await t.pump(const Duration(seconds: 5));
    await settle(t);
    expect(find.textContaining('No answer from your computer'), findsOneWidget);
    await page(t, 'Applications'); // opened for the first time while there is no answer
    expect(find.textContaining('No answer from your computer'), findsOneWidget, reason: 'said once');
    wire.off = false;
    await t.pump(const Duration(seconds: 6));
    await settle(t);
    expect(find.textContaining('No answer from your computer'), findsNothing);
    expect(find.text('Ready to send'), findsOneWidget, reason: 'the page loads without a tap');
    await end(t);
  });

  testWidgets('a phone that was taken off the list forgets its pass and says why', (t) async {
    await open(t);
    wire.status = 401;
    await t.pump(const Duration(seconds: 5));
    await settle(t);
    expect(find.text('Pair with your computer'), findsOneWidget);
    expect(find.textContaining('took this phone off its list'), findsOneWidget);
    expect(store.text, isNull);
    await end(t);
  });

  testWidgets('without a pass it asks to pair, and a typed code is looked over first', (t) async {
    await open(t, kept: 'not json');
    expect(find.text('Scan the code'), findsOneWidget);
    await t.tap(find.text('Type it instead'));
    await settle(t);
    await t.tap(find.text('Pair'));
    await settle(t);
    expect(find.textContaining('twelve letters and digits'), findsOneWidget);
    await end(t);
  });

  testWidgets('sun and moon change the look, and the phone remembers which', (t) async {
    await open(t);
    ThemeData look() => Theme.of(t.element(find.byType(Scaffold).first));
    expect(look().scaffoldBackgroundColor, Tones.light.paper, reason: 'it starts as the phone is');
    await t.tap(find.byTooltip('Dark colours'));
    await settle(t);
    expect((look().brightness, look().scaffoldBackgroundColor, store.kept['look']), (Brightness.dark, Tones.dark.paper, 'dark'));
    await t.tap(find.byTooltip('Light colours'));
    await settle(t);
    expect((look().brightness, store.kept['look']), (Brightness.light, 'light'));
    t.platformDispatcher.platformBrightnessTestValue = Brightness.dark;
    await settle(t);
    expect(look().brightness, Brightness.light, reason: 'your choice comes before the phone\u2019s');
    await t.tap(find.byTooltip('Settings'));
    await settle(t);
    await t.tap(find.text('Same as this phone'));
    await settle(t);
    expect((look().brightness, store.kept['look']), (Brightness.dark, 'system'));
    await end(t);
  });

  test('the chosen look is there again, also without a computer', () async {
    final store = Memory(null)..kept['look'] = 'dark', shikra = Shikra(store: store, wire: (_) => Fake());
    await shikra.begin();
    expect((shikra.look.value, shikra.link), (ThemeMode.dark, null));
    shikra.dispose();
    final odd = Shikra(store: Memory(null)..kept['look'] = 'purple', wire: (_) => Fake());
    await odd.begin();
    expect(odd.look.value, ThemeMode.system);
    odd.dispose();
  });

  test('other addresses of the computer are remembered', () async {
    final store = Memory(pass), shikra = Shikra(store: store, wire: (_) => Fake());
    await shikra.begin();
    await Future<void>.delayed(const Duration(milliseconds: 50));
    expect(shikra.link!.addresses, ['10.0.0.5', '10.0.0.9', 'DESK.local']);
    expect(Link.fromJson(jsonDecode(store.text!))!.addresses, contains('10.0.0.9'));
    shikra.dispose();
  });
}
