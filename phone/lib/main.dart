import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'pages/applications.dart';
import 'pages/jobs.dart';
import 'pages/more.dart';
import 'pages/pair.dart';
import 'pages/questions.dart';
import 'pages/today.dart';
import 'shikra.dart';
import 'theme.dart';
import 'widgets.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(App(Shikra()..begin()));
}

class App extends StatefulWidget {
  const App(this.shikra, {super.key});
  final Shikra shikra;
  @override
  State<App> createState() => _AppState();
}

class _AppState extends State<App> {
  late final _life = AppLifecycleListener(onShow: () => widget.shikra.awake(true), onHide: () => widget.shikra.awake(false));

  @override
  void initState() {
    super.initState();
    _life;
  }

  @override
  void dispose() {
    _life.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Room(
    shikra: widget.shikra,
    child: ValueListenableBuilder(
      valueListenable: widget.shikra.look,
      builder: (_, look, home) => MaterialApp(title: 'Shikra', debugShowCheckedModeBanner: false, theme: theme(Brightness.light), darkTheme: theme(Brightness.dark), themeMode: look, home: home),
      child: const _Start(),
    ),
  );
}

class _Start extends StatelessWidget {
  const _Start();
  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context);
    return !shikra.started ? const Scaffold() : shikra.link == null ? const PairPage() : const Home();
  }
}

class Home extends StatefulWidget {
  const Home({super.key});
  @override
  State<Home> createState() => _HomeState();
}

class _HomeState extends State<Home> {
  static const _shared = MethodChannel('shikra/shared');
  int _at = 0;
  final _seen = {0}; // pages are built when they are first opened, and kept

  @override
  void initState() {
    super.initState();
    _shared.setMethodCallHandler((call) async => call.method == 'shared' ? _take('${call.arguments}') : null);
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      try {
        _take(await _shared.invokeMethod<String>('take') ?? '');
      } on MissingPluginException {
        return; // only Android hands over what you share
      }
    });
  }

  void _take(String text) {
    if (text.isEmpty || !mounted) return;
    Navigator.of(context).popUntil((r) => r.isFirst);
    _go(1);
    addLink(context, text);
  }

  void _go(int page) => setState(() {
    _at = page;
    _seen.add(page);
  });

  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), now = shikra.now, a = now?.m('applications') ?? {};
    Widget count(int n, IconData icon) => Badge(isLabelVisible: n > 0, backgroundColor: context.tones.mark, textColor: context.tones.markInk, label: Text('$n'), child: Icon(icon));
    return PopScope(
      canPop: _at == 0,
      onPopInvokedWithResult: (did, _) => did ? null : _go(0),
      child: Scaffold(
        appBar: AppBar(
          title: Text(const ['Shikra', 'Jobs', 'Questions', 'Applications'][_at]),
          actions: [
            if (now?.yes('demo') ?? false) const Padding(padding: EdgeInsets.only(right: 4), child: Mark('Demo', tone: Tone.eye)),
            if (_at == 1) IconButton(tooltip: 'Add a posting', icon: const Icon(Icons.add_link), onPressed: () => addLink(context)),
            const _SunOrMoon(),
            IconButton(tooltip: 'Settings', icon: const Icon(Icons.settings_outlined), onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const More()))),
            const SizedBox(width: 4),
          ],
        ),
        body: Column(children: [
          if (shikra.lost.isNotEmpty) Padding(padding: const EdgeInsets.fromLTRB(16, 4, 16, 10), child: Say(shikra.lost, tone: Tone.no, children: [Do('Try again', shikra.poll)])),
          Expanded(
            child: now == null
                ? shikra.lost.isEmpty ? const Center(child: CircularProgressIndicator()) : const SizedBox()
                : IndexedStack(index: _at, children: [for (final (i, page) in [Today(go: _go), const Jobs(), Questions(go: _go), Applications(go: _go)].indexed) _seen.contains(i) ? page : const SizedBox()]),
          ),
          const _Doing(),
        ]),
        bottomNavigationBar: DecoratedBox(
          decoration: BoxDecoration(border: Border(top: BorderSide(color: context.tones.line))),
          child: NavigationBar(
            selectedIndex: _at, onDestinationSelected: _go,
            destinations: [
              const NavigationDestination(icon: Icon(Icons.today_outlined), label: 'Today'),
              const NavigationDestination(icon: Icon(Icons.work_outline), label: 'Jobs'),
              NavigationDestination(icon: count(a.n('questions'), Icons.chat_bubble_outline), label: 'Questions'),
              NavigationDestination(icon: count(a.n('ready'), Icons.send_outlined), label: 'Applications'),
            ],
          ),
        ),
      ),
    );
  }
}

/// The other of the two looks, one tap away.
class _SunOrMoon extends StatelessWidget {
  const _SunOrMoon();
  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return IconButton(tooltip: dark ? 'Light colours' : 'Dark colours', icon: Icon(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined), onPressed: () => Room.read(context).wear(dark ? ThemeMode.light : ThemeMode.dark));
  }
}

/// What the computer is doing for you at the moment.
class _Doing extends StatelessWidget {
  const _Doing();
  static const _names = {'search': 'Searching', 'prepare': 'Preparing', 'github': 'Reading your GitHub', 'auto': 'Applying'};
  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), live = shikra.engine.m('now');
    final rows = <(String, String, double?)>[
      if (live.isNotEmpty) ('${live.s('mode') == 'practice' ? 'Practice' : live.s('mode') == 'send' ? 'Sending' : 'Filling'}: ${live.s('title')}', live.s('words'), null),
      for (final t in (shikra.now?.m('tasks') ?? {}).values)
        if ((t as Map)['state'] == 'running') (_names[t.s('name')] ?? 'Working', t.s('stage') == 'Starting' && t.s('words').isNotEmpty ? t.s('words') : t.s('stage'), t.n('of') > 0 ? t.n('done') / t.n('of') : null),
    ];
    if (rows.isEmpty) return const SizedBox(width: double.infinity);
    return Material(
      color: context.tones.card,
      child: Column(children: [
        for (final (title, words, part) in rows) ...[
          LinearProgressIndicator(value: part, minHeight: 2.5),
          Padding(padding: const EdgeInsets.fromLTRB(16, 8, 16, 9), child: Row(children: [Expanded(child: Text(title, style: context.strong.copyWith(fontSize: 14), maxLines: 1, overflow: TextOverflow.ellipsis)), const SizedBox(width: 10), Flexible(child: Text(words, style: context.small, maxLines: 1, overflow: TextOverflow.ellipsis))])),
        ],
      ]),
    );
  }
}
