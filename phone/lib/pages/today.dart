import 'package:flutter/material.dart';

import '../shikra.dart';
import '../sky.dart';
import '../theme.dart';
import '../widgets.dart';
import 'job.dart';

/// What needs you now.
class Today extends StatelessWidget {
  const Today({super.key, required this.go});
  final void Function(int page) go;

  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), now = shikra.now;
    if (now == null) return const SizedBox();
    final a = now.m('applications'), jobs = now.m('jobs'), today = now.m('today'), hour = DateTime.now().hour, open = shikra.engine.maps('open').length;
    final needs = <(int, String, String, String, VoidCallback, bool)>[
      if (open > 0) (open, open == 1 ? 'Form is open on your computer' : 'Forms are open on your computer', 'Read it over and press Submit there.', 'Show', () => go(3), false),
      if (a.n('ready') > 0) (a.n('ready'), a.n('ready') == 1 ? 'Application is ready to go' : 'Applications are ready to go', 'Every required question is answered.', 'Review', () => go(3), true),
      if (a.n('questions') > 0) (a.n('questions'), a.n('questions') == 1 ? 'Question waits for you' : 'Questions wait for you', 'One answer serves every form that asks.', 'Answer', () => go(2), a.n('ready') == 0),
      if (a.n('fill') > 0) (a.n('fill'), a.n('fill') == 1 ? 'Application is ready to fill' : 'Applications are ready to fill', 'Shikra fills it on your computer, and you press Submit there.', 'Open', () => go(3), false),
      if (a.n('stopped') > 0) (a.n('stopped'), a.n('stopped') == 1 ? 'Application stopped' : 'Applications stopped', 'Each says why.', 'Look', () => go(3), false),
      if (a.n('shut') > 0) (a.n('shut'), a.n('shut') == 1 ? 'Form was filled, and its window is closed' : 'Forms were filled, and their windows are closed', 'Say whether you sent it, or fill it again.', 'Look', () => go(3), false),
      if (a.n('unconfirmed') > 0) (a.n('unconfirmed'), 'May have gone through', 'The site never said so. Check your email.', 'Look', () => go(3), false),
    ];
    return Load('/jobs?show=fit&size=6', told: true, builder: (context, best, _) {
      final items = Json.from(best).maps('items'), total = Json.from(best).n('total');
      return Pages([
        Sky(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('${hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'}${now.s('person').isEmpty ? '' : ', ${now.s('person')}'}', style: context.title),
          const SizedBox(height: 3),
          Text(today.n('sent') > 0 ? '${plural(today.n('sent'), 'application')} sent today, of at most ${today.n('cap')}.' : 'Nothing sent today yet.', style: context.soft),
        ])),
        if (needs.isNotEmpty)
          Sheet([
            for (final (n, what, more, words, tap, main) in needs)
              Row(children: [
                _Count(n, main),
                const SizedBox(width: 12),
                Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(what, style: context.strong), Text(more, style: context.small)])),
                const SizedBox(width: 8),
                main ? FilledButton(onPressed: tap, child: Text(words)) : OutlinedButton(onPressed: tap, child: Text(words)),
              ]),
          ]),
        Part(
          'Best for you now',
          note: now['last_search'] == null ? '' : 'Last searched ${ago(now.s('last_search'))}',
          beside: total > 0 ? TextButton(onPressed: () => go(1), child: Text('All $total')) : null,
          children: [
            if (items.isEmpty) Say(now['last_search'] == null ? 'No search yet. The first one takes about two minutes.' : 'Nothing new that fits. Search again tomorrow.') else Sheet([for (final j in items) Plain(JobRow(j, short: true))]),
            const SizedBox(height: 12),
            if (now.s('missed').isNotEmpty && !shikra.running('search')) Padding(padding: const EdgeInsets.only(bottom: 12), child: Say(now.s('missed'), tone: Tone.eye, more: 'Check the computer’s internet connection, then search again.')),
            Wrap(spacing: 8, runSpacing: 8, children: [
              Do(shikra.running('search') ? 'Searching' : 'Search for new jobs', () => act<dynamic>(context, (s) => s.post('/search'), (_) => 'Searching. This takes about two minutes.'), icon: Icons.search, busy: shikra.running('search')),
              if (jobs.n('strong') > 0) Do('Prepare the best 5', () => act<dynamic>(context, (s) => s.post('/prepare', {'best': 5}), (r) => 'Preparing ${plural((r['ids'] as List).length, 'application')}')),
            ]),
          ],
        ),
      ]);
    });
  }
}

class _Count extends StatelessWidget {
  const _Count(this.n, this.first);
  final int n;
  final bool first;
  @override
  Widget build(BuildContext context) {
    final (ink, back) = context.tones.count(first);
    return Container(constraints: const BoxConstraints(minWidth: 46), alignment: null, padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 9), decoration: BoxDecoration(color: back, borderRadius: BorderRadius.circular(12)), child: Text('$n', textAlign: TextAlign.center, style: context.title.copyWith(fontSize: 19, color: ink, fontFeatures: numbers)));
  }
}

const states = {'prepared': (Tone.blue, 'Prepared'), 'filled': (Tone.eye, 'Filled'), 'submitted': (Tone.ok, 'Sent'), 'unconfirmed': (Tone.eye, 'Not confirmed'), 'stopped': (Tone.no, 'Stopped')};

/// One job in a list.
class JobRow extends StatelessWidget {
  const JobRow(this.j, {super.key, this.short = false});
  final Json j;
  final bool short;
  @override
  Widget build(BuildContext context) {
    final also = j.maps('also').length, state = states[j.m('app').s('state')];
    return InkWell(
      onTap: () => openJob(context, j.s('id')),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          SizedBox(
            width: 48,
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Semantics(label: 'Fits ${j.n('score')} of 100', excludeSemantics: true, child: Text(j['score'] == null ? '–' : '${j.n('score')}', style: context.head.copyWith(fontSize: 19, color: context.tones.edge, fontFeatures: numbers))), const SizedBox(height: 4), Bars(j.n('score'), verdict: j.s('verdict'), width: 38, height: 9)]),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(j.s('title'), style: context.strong, maxLines: 3, overflow: TextOverflow.ellipsis),
              const SizedBox(height: 2),
              Text('${place(j)}${also > 0 ? ' and ${plural(also, 'more place')}' : ''}', style: context.small, maxLines: 2, overflow: TextOverflow.ellipsis),
              if (!short)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Wrap(spacing: 5, runSpacing: 5, children: [if (state != null) Mark(state.$2, tone: state.$1), Mark(j.s('level') == 'Not stated' ? 'Level not stated' : j.s('level')), if (j.s('way') == 'send') const Mark('Shikra can send it'), if (j.s('way') == 'hand') const Mark('By hand')]),
                ),
            ]),
          ),
          const SizedBox(width: 8),
          Text(_age(j), style: context.small.copyWith(color: context.tones.faint, fontFeatures: numbers)),
        ]),
      ),
    );
  }

  static String _age(Json j) => shortAge(j.s('posted_at').isEmpty ? j.s('first_seen') : j.s('posted_at'));
}

String shortAge(String iso) => short(iso);
