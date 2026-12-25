import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:url_launcher/url_launcher.dart';

import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';
import 'applications.dart' show outcomes;

void openJob(BuildContext context, String id) => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => JobPage(id)));

const sending = 'Your computer fills the form, presses Submit, and keeps the site’s confirmation with a picture. A form that asks something new, or shows a check for humans, stops and waits for you.';
const _tabs = {'fit': 'Fit', 'cv': 'CV and projects', 'questions': 'Questions', 'letter': 'Letter', 'posting': 'Posting', 'proof': 'Pictures'};

/// Everything about one job.
class JobPage extends StatefulWidget {
  const JobPage(this.id, {super.key});
  final String id;
  @override
  State<JobPage> createState() => _JobPageState();
}

class _JobPageState extends State<JobPage> {
  String _tab = 'fit';
  bool _read = false;

  void _show(String tab) => setState(() => _tab = tab);

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(),
    body: Load('/jobs/${widget.id}', builder: (context, data, load) {
      final j = Json.from(data), app = j['app'] == null ? null : j.m('app'), waits = app?.m('readiness').maps('waits').length ?? 0;
      if (j.s('read_state') == 'title' && !_read) {
        _read = true; // one that is known by its title only is read when you open it
        WidgetsBinding.instance.addPostFrameCallback((_) async {
          if (!context.mounted) return;
          final got = await act<dynamic>(context, (s) => s.post('/jobs/${widget.id}/read'));
          if (got != null && mounted) load.set(got);
        });
      }
      final proof = j['practice'] != null || app?.m('evidence')['filled'] != null || app?.m('evidence')['sent'] != null;
      final tabs = [for (final t in _tabs.keys) if (t != 'proof' || proof) t];
      final at = tabs.contains(_tab) ? _tab : 'fit';
      return CustomScrollView(physics: const AlwaysScrollableScrollPhysics(), slivers: [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
          sliver: SliverToBoxAdapter(
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              Text(j.s('title'), style: context.title),
              const SizedBox(height: 4),
              Text('${place(j)}${j.s('posted_at').isEmpty ? '' : ', posted ${ago(j.s('posted_at'))}'}', style: context.soft),
              const SizedBox(height: 14),
              _Actions(j, load, _show),
              const SizedBox(height: 6),
              _Small(j, load),
            ]),
          ),
        ),
        SliverPersistentHeader(pinned: true, delegate: _TabBar([for (final t in tabs) (t, _tabs[t]!, t == 'questions' ? waits : 0)], at, _show, context.tones)),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(16, 18, 16, 40),
          sliver: SliverToBoxAdapter(
            child: switch (at) { 'cv' => _Cv(j, app, load), 'questions' => _Questions(j, app, load), 'letter' => _Letter(app, load, key: ValueKey(app?['id'])), 'posting' => _Posting(j), 'proof' => _Proof(j), _ => _Fit(j, load) },
          ),
        ),
      ]);
    }),
  );
}

class _TabBar extends SliverPersistentHeaderDelegate {
  _TabBar(this.items, this.at, this.set, this.tones);
  final List<(String, String, int)> items;
  final String at;
  final void Function(String) set;
  final Tones tones;
  @override
  double get minExtent => 48;
  @override
  double get maxExtent => 48;
  @override
  bool shouldRebuild(_TabBar old) => old.at != at || old.tones != tones || '${old.items}' != '$items';
  @override
  Widget build(BuildContext context, double shrink, bool overlaps) => DecoratedBox(
    decoration: BoxDecoration(color: tones.paper, border: Border(bottom: BorderSide(color: tones.line))),
    child: _Tabs(items, at, set),
  );
}

class _Tabs extends StatefulWidget {
  const _Tabs(this.items, this.at, this.set);
  final List<(String, String, int)> items;
  final String at;
  final void Function(String) set;
  @override
  State<_Tabs> createState() => _TabsState();
}

class _TabsState extends State<_Tabs> {
  final _scroll = ScrollController(), _mine = GlobalKey();

  @override
  void didUpdateWidget(_Tabs old) {
    super.didUpdateWidget(old);
    if (old.at == widget.at) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final tab = _mine.currentContext?.findRenderObject();
      if (tab != null && _scroll.hasClients) _scroll.position.ensureVisible(tab, alignment: .5, duration: const Duration(milliseconds: 200));
    });
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    controller: _scroll, scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 8),
    child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      for (final (key, label, count) in widget.items)
        Semantics(
          key: key == widget.at ? _mine : null, selected: key == widget.at, button: true,
          child: InkWell(
            onTap: () => widget.set(key),
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 11), alignment: Alignment.center,
              decoration: BoxDecoration(border: Border(bottom: BorderSide(color: key == widget.at ? context.tones.edge : Colors.transparent, width: 3))),
              child: Row(children: [Text(label, style: context.soft.copyWith(color: key == widget.at ? context.tones.of(Tone.eye).$1 : context.tones.slate, fontWeight: key == widget.at ? FontWeight.w700 : FontWeight.w500)), if (count > 0) Padding(padding: const EdgeInsets.only(left: 6), child: Mark('$count', tone: Tone.eye))]),
            ),
          ),
        ),
    ]),
  );
}

/// What to do next, by how the application stands.
class _Actions extends StatelessWidget {
  const _Actions(this.j, this.load, this.show);
  final Json j;
  final LoadState load;
  final void Function(String tab) show;

  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), engine = shikra.engine, app = j['app'] == null ? null : j.m('app'), id = app?['id'], ready = app?.m('readiness') ?? {};
    final live = engine.m('now'), line = engine.maps('line'), open = engine.maps('open').where((o) => o['id'] == id).firstOrNull;
    Future<void> run(String mode, String said) async => act<dynamic>(context, (s) => s.post('/applications/$id/go', {'mode': mode}), (_) => said);
    Future<void> prepare(bool again) async => act<dynamic>(context, (s) => s.post('/prepare', {'ids': [j['id']], 'again': again}), (_) => 'Preparing the application');
    Future<void> mark(String state, String said) async {
      await act<dynamic>(context, (s) => s.post('/applications/$id/mark', {'state': state}), (_) => said);
      await load.again();
    }

    Widget group(List<Widget> buttons, [String words = '']) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Wrap(spacing: 8, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: buttons), if (words.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 8), child: Text(words, style: context.small))]);
    final practice = Do('Practice run', () => run('practice', 'Practice run started. Nothing will be sent.'), icon: Icons.play_arrow_outlined);
    Do fill(bool main) => Do('Fill it for me', () => run('fill', 'Opening the form on your computer'), icon: Icons.web_asset, kind: main ? Kind.main : Kind.plain);

    if (shikra.running('prepare') && shikra.task('prepare')['job'] == j['id']) return Say(shikra.task('prepare').s('words').isEmpty ? 'Preparing' : shikra.task('prepare').s('words'), tone: Tone.blue, more: 'The CV, the projects and the answers, all from your own facts. About ten seconds.');
    if (live['job_id'] == j['id']) return Say(live.s('words'), tone: Tone.blue, more: live.s('mode') == 'practice' ? 'A practice run: nothing can leave the page.' : 'On your computer.');
    if (line.any((o) => o['job_id'] == j['id'])) return live.isEmpty ? const Say('Starting', tone: Tone.blue, more: 'On your computer.') : const Say('Waiting its turn', tone: Tone.blue, more: 'One form is filled at a time.');
    if (app?.s('state') == 'submitted') {
      return Say('Sent ${when(app!.s('submitted_at'))}', tone: Tone.ok, quote: app.m('evidence').s('words'), children: [
        PopupMenuButton<String>(
          tooltip: 'Where it stands', color: context.tones.card, initialValue: j.s('status'),
          onSelected: (s) async { await act<dynamic>(context, (x) => x.post('/jobs/${j['id']}/status', {'status': s}), (_) => 'Noted'); await load.again(); },
          itemBuilder: (_) => [for (final o in outcomes.entries) PopupMenuItem(value: o.key, child: Text(o.value))],
          child: Container(padding: const EdgeInsets.fromLTRB(12, 9, 8, 9), decoration: BoxDecoration(color: context.tones.card, borderRadius: BorderRadius.circular(9), border: Border.all(color: context.tones.line)), child: Row(mainAxisSize: MainAxisSize.min, children: [Text(outcomes[j.s('status')] ?? 'Waiting to hear', style: context.strong), const Icon(Icons.expand_more, size: 20)])),
        ),
        if (app.m('evidence')['by'] != null) Do('It was not sent after all', () => mark('prepared', 'Taken back'), kind: Kind.bare),
      ]);
    }
    if (app?.s('state') == 'unconfirmed') {
      return Say('This one may have gone through', tone: Tone.eye, more: app!.s('why'), children: [
        Do('It was sent', () => mark('submitted', 'Marked as sent')),
        Do('It was not sent', () => mark('prepared', 'You can send it again')),
      ]);
    }
    if (j.s('read_state') == 'closed') return Say('This posting is closed', tone: Tone.no, more: 'Last looked at ${ago(j.s('read_at'))}.');
    if (j.s('way') == 'hand') {
      return Say('Apply to this one yourself', tone: Tone.eye, more: 'This site forbids programs and bans accounts for using them, so Shikra never opens it. Prepare the application here, then copy your answers across.', children: app == null ? [Do('Prepare application', () => prepare(false), kind: Kind.main)] : [Do('See the answers', () => show('questions')), Do('I applied', () => mark('submitted', 'Marked as sent'))]);
    }
    if (app == null) {
      final before = j.maps('sent_before').firstOrNull;
      return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (before != null) Padding(padding: const EdgeInsets.only(bottom: 10), child: Say('You ${before['sure'] == false ? 'may have applied' : 'applied'} to ${j.s('company')} ${ago(before.s('at'))}, for ${before.s('title')}.', tone: Tone.eye)),
        group([Do('Prepare application', () => prepare(false), kind: Kind.main)], 'Picks your projects, makes the CV and answers the questions. Nothing is sent.'),
      ]);
    }
    if (open != null) {
      return Say('Its form is open on your computer', tone: Tone.eye, more: open.s('words'), children: [
        Do('Fill this page', () => act<dynamic>(context, (s) => s.post('/applications/$id/refill'), (_) => 'Filling the page that is open')),
        Do('I sent it', () => mark('submitted', 'Marked as sent')),
        Do('Close it', () => act<dynamic>(context, (s) => s.post('/applications/$id/close')), kind: Kind.bare),
      ]);
    }
    final story = app.s('why').isNotEmpty && app.s('state') != 'prepared' ? Padding(padding: const EdgeInsets.only(bottom: 10), child: Say(app.s('why'), tone: Tone.no)) : null;
    final sent = app.s('state') != 'prepared' ? Do('It was sent', () => mark('submitted', 'Marked as sent'), kind: Kind.bare) : null;
    final waits = ready.maps('waits').length;
    final trial = j['practice'] == null ? null : j.m('practice');
    final Widget next;
    if (!ready.yes('cv')) {
      next = Say('The CV could not be made', tone: Tone.no, more: app.m('cv').s('problem').isEmpty ? app.s('why') : app.m('cv').s('problem'), children: [Do('Try again', () => prepare(true), kind: Kind.main)]);
    } else if (waits > 0) {
      next = group([Do('Answer ${plural(waits, 'question')}', () => show('questions'), kind: Kind.main), fill(false), practice, ?sent], 'These need you: your own words, a fact Shikra does not know, or something to agree to. You can also fill the form now and answer them there.');
    } else if (ready.yes('ready') && j.s('way') == 'send') {
      next = group([
        Do('Send it', () async {
          if (await sure(context, 'Send this application?', sending, 'Send it', more: Padding(padding: const EdgeInsets.only(bottom: 10), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(j.s('title'), style: context.strong), Text(place(j), style: context.small)])))) await run('send', 'Sending. The proof will be kept.');
        }, icon: Icons.send_outlined, kind: Kind.main),
        fill(false), practice, ?sent,
      ], 'Every required question is answered.');
    } else {
      next = group([fill(true), practice, ?sent], ready.yes('known') ? 'This form has several steps or its own rules, so you press Submit yourself, on your computer.' : 'Its questions only show once the form is open. Shikra fills what it knows and leaves the rest, and Submit, to you.');
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      ?story, next,
      if (trial != null) InkWell(onTap: () => show('proof'), child: Padding(padding: const EdgeInsets.only(top: 8), child: Text.rich(TextSpan(style: context.small, children: [TextSpan(text: 'Practice run ${ago(trial.s('updated_at'))}: ${trial.s('why').isEmpty ? 'it did not get through.' : trial.s('why')} '), TextSpan(text: 'See the picture', style: TextStyle(color: context.tones.blue, decoration: TextDecoration.underline, decorationColor: context.tones.blue))])))),
    ]);
  }
}

class _Small extends StatelessWidget {
  const _Small(this.j, this.load);
  final Json j;
  final LoadState load;
  @override
  Widget build(BuildContext context) {
    final status = j.s('status');
    Future<void> to(String s, String said) async {
      await act<dynamic>(context, (x) => x.post('/jobs/${j['id']}/status', {'status': s}), (_) => said);
      await load.again();
    }

    return Wrap(children: [
      Do('Posting', () async {
        final to = Uri.tryParse(j.s('url'));
        if (to != null && to.scheme.startsWith('http')) await launchUrl(to, mode: LaunchMode.externalApplication);
      }, icon: Icons.open_in_new, kind: Kind.bare),
      if (status == 'saved') Do('Saved', () => to('new', ''), icon: Icons.bookmark, kind: Kind.bare) else if (status == 'new' || status == 'hidden') Do('Save', () => to('saved', 'Saved'), icon: Icons.bookmark_border, kind: Kind.bare),
      if (status == 'hidden') Do('Show again', () => to('new', ''), icon: Icons.visibility_outlined, kind: Kind.bare) else if (status != 'applied') Do('Hide', () => to('hidden', 'Hidden. Find it under Hidden.'), icon: Icons.visibility_off_outlined, kind: Kind.bare),
    ]);
  }
}

class _Fit extends StatefulWidget {
  const _Fit(this.j, this.load);
  final Json j;
  final LoadState load;
  @override
  State<_Fit> createState() => _FitState();
}

class _FitState extends State<_Fit> {
  late final _notes = TextEditingController(text: widget.j.s('notes'));
  late String _said = widget.j.s('notes');

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  Future<void> _note() async {
    if (_notes.text == _said) return;
    _said = _notes.text;
    await act<dynamic>(context, (s) => s.put('/jobs/${widget.j['id']}/notes', {'notes': _said}), (_) => 'Noted');
  }

  @override
  Widget build(BuildContext context) {
    final j = widget.j, f = j.m('fit'), points = f.m('points');
    const parts = {'skills': ('Skills', 45), 'level': ('Level', 20), 'role': ('Kind of work', 20), 'place': ('Place', 10), 'fresh': ('How new it is', 5)};
    Widget skills(List<(String, Tone)> all) => Wrap(spacing: 6, runSpacing: 6, children: [for (final (words, tone) in all) Mark(words, tone: tone)]);
    final have = f.maps('have'), near = f.maps('near'), missing = f.maps('missing');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (points.isEmpty) Text('Not scored yet.', style: context.soft) else ...[
        Sheet([
          Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text('${j.n('score')}', style: context.title.copyWith(fontSize: 34, height: 1.15, color: context.tones.edge, fontFeatures: numbers)), Text('Out of 100', style: context.soft)]),
          for (final MapEntry(key: k, value: (name, most)) in parts.entries)
            LayoutBuilder(builder: (context, box) => Row(children: [
              SizedBox(width: 104, child: Text(name, style: context.soft)),
              Expanded(child: LayoutBuilder(builder: (context, room) => Bars(100 * points.n(k) / most, verdict: j.s('verdict'), width: room.maxWidth, height: 9))),
              SizedBox(width: 68, child: Text('${points.n(k)} of $most', textAlign: TextAlign.end, style: context.small.copyWith(fontFeatures: numbers))),
            ])),
        ], lines: false, pad: const EdgeInsets.symmetric(horizontal: 16, vertical: 7)),
        for (final g in f.maps('gates')) Padding(padding: const EdgeInsets.only(top: 12), child: Say(g.s('text'), tone: Tone.no, quote: g.s('quote'))),
        for (final g in f.maps('warnings')) Padding(padding: const EdgeInsets.only(top: 12), child: Say(g.s('text'), tone: Tone.eye, quote: g.s('quote'))),
        if (f.words('reasons').isNotEmpty) Padding(padding: const EdgeInsets.only(top: 24), child: Part('Why it fits', children: [for (final r in f.words('reasons')) Padding(padding: const EdgeInsets.only(bottom: 6), child: Text(r, style: context.plain))])),
        if (have.length + near.length + missing.length > 0)
          Padding(
            padding: const EdgeInsets.only(top: 18),
            child: Part('The skills it names', children: [
              if (have.isNotEmpty) skills([for (final s in have) (s.s('name'), Tone.warm)]),
              if (near.isNotEmpty) ...[const SizedBox(height: 12), Text('You know something close', style: context.small), const SizedBox(height: 6), skills([for (final s in near) ('${s.s('name')}, you know ${s.s('close')}', Tone.blue)])],
              if (missing.isNotEmpty) ...[const SizedBox(height: 12), Text('Not on your CV or in your code', style: context.small), const SizedBox(height: 6), skills([for (final s in missing) (s.s('name'), Tone.quiet)])],
            ]),
          ),
      ],
      if (j.maps('also').isNotEmpty) Padding(padding: const EdgeInsets.only(top: 18), child: Text('The same job in ${j.maps('also').map((a) => a.s('location').isEmpty ? 'another place' : a.s('location')).join(', ')}.', style: context.soft)),
      const SizedBox(height: 22),
      Text('Your notes', style: context.strong),
      const SizedBox(height: 6),
      TextField(controller: _notes, minLines: 2, maxLines: 8, textCapitalization: TextCapitalization.sentences, decoration: const InputDecoration(hintText: 'A contact, a deadline, what to ask'), onTapOutside: (_) { FocusScope.of(context).unfocus(); _note(); }),
    ]);
  }
}

class _Cv extends StatelessWidget {
  const _Cv(this.j, this.app, this.load);
  final Json j;
  final Json? app;
  final LoadState load;
  @override
  Widget build(BuildContext context) {
    final cv = app?.m('cv') ?? {};
    if (!cv.yes('there')) return Text(cv.s('problem').isEmpty ? 'Prepare the application and the CV for this job is made here, in your own layout and your own words.' : cv.s('problem'), style: context.soft);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Shot('/applications/${app!['id']}/cv.png?v=${Uri.encodeComponent(cv.s('made_at'))}', about: 'The CV for this job', height: 300),
      const SizedBox(height: 8),
      Text('${plural(cv['pages'] == null ? 1 : cv.n('pages'), 'page')}, made from your ${cv.s('base')} CV. Tap to read it.', style: context.small),
      const SizedBox(height: 22),
      Part('Projects on it', note: 'Chosen from your GitHub for this job', children: [
        Sheet([for (final p in cv.maps('projects')) Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(p.s('title'), style: context.strong), const SizedBox(height: 2), Text(p.s('why'), style: context.small)])]),
        if (cv.words('dropped').isNotEmpty) Padding(padding: const EdgeInsets.only(top: 8), child: Text('No room for ${cv.words('dropped').join(', ')}.', style: context.small)),
      ]),
      const SizedBox(height: 22),
      Part('Checked in the finished PDF', children: [for (final c in cv.maps('checks')) Padding(padding: const EdgeInsets.only(bottom: 6), child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [Icon(c.yes('ok') ? Icons.check : Icons.error_outline, size: 18, color: context.tones.of(c.yes('ok') ? Tone.ok : Tone.no).$1), const SizedBox(width: 8), Expanded(child: Text(c.s('text'), style: context.soft))]))]),
      if (app!.s('state') != 'submitted') Padding(padding: const EdgeInsets.only(top: 14), child: Align(alignment: Alignment.centerLeft, child: Do('Make it again', () => act<dynamic>(context, (s) => s.post('/prepare', {'ids': [j['id']], 'again': true}), (_) => 'Making it again'), icon: Icons.refresh))),
    ]);
  }
}

class _Questions extends StatelessWidget {
  const _Questions(this.j, this.app, this.load);
  final Json j;
  final Json? app;
  final LoadState load;

  @override
  Widget build(BuildContext context) {
    final app = this.app;
    if (app == null) return Text(j.n('asks') > 0 ? 'Its form asks ${plural(j.n('asks'), 'question')}. Prepare the application to see the answers.' : 'Prepare the application to see its questions and your answers.', style: context.soft);
    final rows = app.maps('answers').where((a) => a.s('kind') != 'file').toList();
    if (rows.isEmpty) return Text('This site does not publish its questions. They are listed here after the form has been filled once, in a practice run too.', style: context.soft);
    Future<void> save(Json a, Object? value) async {
      final got = await act<dynamic>(context, (s) => s.put('/applications/${app['id']}/answers', {'answers': [{'id': a['id'], 'value': value}]}), (_) => 'Saved');
      if (got != null) load.set({...j, 'app': got});
    }

    bool at(Json a, List<String> s) => s.contains(a.s('state'));
    if (app.s('state') == 'submitted') return Sheet([for (final a in rows) Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(a.s('label'), style: context.small), Text(blank(a['value']) ? 'Left empty' : shown(a['value']), style: context.plain)])]);
    final needs = rows.where((a) => a.yes('required') && at(a, ['needs', 'consent'])).toList(), drafts = rows.where((a) => at(a, ['draft'])).toList(), done = rows.where((a) => at(a, ['fact', 'saved', 'decline'])).toList();
    final rest = rows.where((a) => !needs.contains(a) && !drafts.contains(a) && !done.contains(a)).toList();
    Widget card(Json a) => Column(key: ValueKey(a.s('id')), crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(a.s('label'), style: context.strong),
      if (a.s('source').isNotEmpty && a.s('state') != 'saved') Padding(padding: const EdgeInsets.only(top: 3), child: Text(cap(a.s('source')), style: context.small)),
      const SizedBox(height: 10),
      Answer(a, (v) => save(a, v)),
      if (a.s('state') == 'draft') Padding(padding: const EdgeInsets.only(top: 10), child: Do('This is right', () => save(a, a['value']), icon: Icons.check)),
    ]);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (needs.isNotEmpty) ...[
        Part('These need you', beside: app.n('draftable') > 0 ? Do('Draft ${app.n('draftable')} with Claude', () async {
          final got = await act<dynamic>(context, (s) => s.post('/applications/${app['id']}/draft', const {}, const Duration(minutes: 4)), (r) => (r['written'] ?? 0) > 0 ? '${plural(r['written'], 'draft')} to check' : 'Claude found nothing in your facts for these');
          if (got != null) load.set({...j, 'app': got});
        }) : null, children: [
          if (app.s('no_ai').isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 10), child: Say('They want answers without AI, so Claude writes none here.', quote: app.s('no_ai'))),
          Sheet([for (final a in needs) card(a)]),
        ]),
        const SizedBox(height: 24),
      ],
      if (drafts.isNotEmpty) ...[Part('Drafts to check', note: 'Shikra is not sure of these. Nothing here is sent until you say it is right.', children: [Sheet([for (final a in drafts) card(a)])]), const SizedBox(height: 24)],
      if (done.isNotEmpty) _Fold('${plural(done.length, 'answer')} from your facts', needs.isEmpty && drafts.isEmpty, [for (final a in done) _Done(a, (v) => save(a, v), key: ValueKey(a.s('id')))]),
      if (rest.isNotEmpty) _Fold('${plural(rest.length, 'optional question')} left empty', false, [for (final a in rest) card(a)]),
    ]);
  }
}

class _Fold extends StatelessWidget {
  const _Fold(this.title, this.open, this.rows);
  final String title;
  final bool open;
  final List<Widget> rows;
  @override
  Widget build(BuildContext context) => Theme(
    data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
    child: ExpansionTile(initiallyExpanded: open, tilePadding: EdgeInsets.zero, childrenPadding: const EdgeInsets.only(bottom: 14), iconColor: context.tones.slate, collapsedIconColor: context.tones.slate, title: Text(title, style: context.strong), children: [Theme(data: Theme.of(context), child: Sheet(rows))]),
  );
}

class _Done extends StatefulWidget {
  const _Done(this.a, this.save, {super.key});
  final Json a;
  final Future<void> Function(Object? value) save;
  @override
  State<_Done> createState() => _DoneState();
}

class _DoneState extends State<_Done> {
  bool _edit = false;
  @override
  Widget build(BuildContext context) {
    final a = widget.a, from = {'saved': 'Your answer', 'decline': 'Not said, as you chose'}[a.s('state')] ?? '';
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(a.s('label'), style: context.small),
      const SizedBox(height: 2),
      if (_edit) Padding(padding: const EdgeInsets.only(top: 6), child: Answer(a, (v) async { await widget.save(v); if (mounted) setState(() => _edit = false); }))
      else Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(child: Padding(padding: const EdgeInsets.only(top: 2), child: Text('${shown(a['value'])}${from.isEmpty ? '' : '\n$from'}${a.s('note').isEmpty ? '' : '\n${cap(a.s('note'))}'}', style: context.plain))),
        IconButton(tooltip: 'Copy', icon: Icon(Icons.copy, size: 18, color: context.tones.slate), onPressed: () { Clipboard.setData(ClipboardData(text: shown(a['value']))); toast(context, 'Copied'); }),
        IconButton(tooltip: 'Change', icon: Icon(Icons.edit_outlined, size: 19, color: context.tones.slate), onPressed: () => setState(() => _edit = true)),
      ]),
    ]);
  }
}

class _Letter extends StatefulWidget {
  const _Letter(this.app, this.load, {super.key});
  final Json? app;
  final LoadState load;
  @override
  State<_Letter> createState() => _LetterState();
}

class _LetterState extends State<_Letter> {
  late final _text = TextEditingController(text: widget.app?.s('letter') ?? '');
  String _note = '';

  @override
  void initState() {
    super.initState();
    _text.addListener(() => setState(() {}));
  }

  @override
  void didUpdateWidget(_Letter old) {
    super.didUpdateWidget(old);
    final now = widget.app?.s('letter') ?? '';
    if (now != (old.app?.s('letter') ?? '') && now != _text.text) _text.text = now;
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final app = widget.app, shikra = Room.of(context);
    if (app == null) return Text('Prepare the application first.', style: context.soft);
    final path = '/applications/${app['id']}/letter', sent = app.s('state') == 'submitted', changed = _text.text.trim() != app.s('letter').trim(), none = app.s('letter').isEmpty && !changed;
    void take(dynamic got) {
      if (got == null || !mounted) return;
      _text.text = Json.from(got).s('letter');
      setState(() => _note = Json.from(got).s('letter_note'));
      widget.load.set({...Json.from(widget.load.data), 'app': got});
    }

    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Used where a form asks for a cover letter. It says only what your CV and projects show.', style: context.soft),
      const SizedBox(height: 12),
      if (_note.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 12), child: Say('$_note Read it, then save it.', tone: Tone.eye)),
      TextField(controller: _text, readOnly: sent, minLines: 10, maxLines: null, style: context.plain, textCapitalization: TextCapitalization.sentences, decoration: const InputDecoration(hintText: 'No letter yet'), onTapOutside: (_) => FocusScope.of(context).unfocus()),
      const SizedBox(height: 12),
      if (!sent)
        Wrap(spacing: 8, runSpacing: 8, children: [
          Do(app.s('letter').isEmpty ? 'Write one from my facts' : 'Write it anew', () async => take(await act<dynamic>(context, (s) => s.post(path, {'claude': false}))), kind: none ? Kind.main : Kind.plain),
          if (shikra.now?.yes('ai') == true && app.s('no_ai').isEmpty) Do('Write it with Claude', () async => take(await act<dynamic>(context, (s) => s.post(path, {'claude': true}, const Duration(minutes: 4))))),
          if (changed || _note.isNotEmpty) Do('Save letter', () async => take(await act<dynamic>(context, (s) => s.put(path, {'letter': _text.text}), (_) => 'Letter saved')), kind: Kind.main),
        ]),
    ]);
  }
}

/// Plain text back into headings, paragraphs and lists.
class _Posting extends StatelessWidget {
  const _Posting(this.j);
  final Json j;
  @override
  Widget build(BuildContext context) {
    final lines = j.s('description').split('\n').map((l) => l.trim()).where((l) => l.isNotEmpty);
    if (lines.isEmpty) return Text(j.s('read_state') == 'unreadable' ? 'The site did not let a program read this posting.' : 'The description has not been read yet.', style: context.soft);
    final item = RegExp(r'^(?:[•·▪◦‣*–-]|\d+[.)])\s+(.*)'), head = RegExp(r'^[A-Z][^.!?]*$');
    return SelectionArea(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        for (final l in lines)
          if (item.firstMatch(l) case final m?)
            Padding(padding: const EdgeInsets.only(bottom: 6, left: 4), child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [Text('•  ', style: context.plain.copyWith(color: context.tones.faint)), Expanded(child: Text(m.group(1)!, style: context.plain))]))
          else if (l.length < 70 && (l.endsWith(':') || head.hasMatch(l)))
            Padding(padding: const EdgeInsets.only(top: 14, bottom: 6), child: Text(l.endsWith(':') ? l.substring(0, l.length - 1) : l, style: context.strong))
          else
            Padding(padding: const EdgeInsets.only(bottom: 10), child: Text(l, style: context.plain)),
      ]),
    );
  }
}

class _Proof extends StatelessWidget {
  const _Proof(this.j);
  final Json j;
  @override
  Widget build(BuildContext context) {
    Widget one(Json app, String title, String note) {
      final e = app.m('evidence'), left = app.maps('answers').where((a) => a['in'] == false && a.yes('required')).toList();
      String at(String key) => '/applications/${app['id']}/evidence/${e.s(key)}?v=${Uri.encodeComponent(app.s('updated_at'))}';
      return Padding(
        padding: const EdgeInsets.only(bottom: 26),
        child: Part(title, note: note, children: [
          if (e['sent'] != null) ...[Text('After Submit', style: context.small), const SizedBox(height: 6), Shot(at('sent'), about: 'The site’s page after sending', height: 300), const SizedBox(height: 14)],
          if (e['filled'] != null) ...[Text('The filled form. Tap to read it.', style: context.small), const SizedBox(height: 6), Shot(at('filled'), about: 'The filled form', from: (e['form_at'] as num? ?? 0).toDouble(), height: 420)],
          if (app.s('state') == 'practice' && left.isNotEmpty) ...[const SizedBox(height: 14), Text('Left open', style: context.small), const SizedBox(height: 6), Sheet([for (final a in left) Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(a.s('label'), style: context.plain), Text(a.s('note').isEmpty ? 'Waits for you' : cap(a.s('note')), style: context.small)])])],
        ]),
      );
    }

    final app = j['app'] == null ? null : j.m('app'), real = app != null && (app.m('evidence')['sent'] != null || app.m('evidence')['filled'] != null) ? app : null, trial = j['practice'] == null ? null : j.m('practice');
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (real != null) one(real, real.s('state') == 'submitted' ? 'Proof' : 'The last time it was filled', real.m('evidence').s('words')),
      if (trial != null) one(trial, 'Practice run', '${trial.s('why')} Nothing was sent.'),
    ]);
  }
}
