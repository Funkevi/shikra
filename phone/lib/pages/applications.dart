import 'package:flutter/material.dart';

import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';
import 'job.dart';

const outcomes = {'applied': 'Waiting to hear', 'interview': 'Interview', 'offer': 'Offer', 'rejected': 'Turned down'};

/// Every application, by what it waits for.
class Applications extends StatefulWidget {
  const Applications({super.key, required this.go});
  final void Function(int page) go;
  @override
  State<Applications> createState() => _ApplicationsState();
}

class _ApplicationsState extends State<Applications> {
  final _off = <int>{}; // the ready ones you unticked

  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), today = shikra.now?.m('today') ?? {};
    return Load('/applications', told: true, builder: (context, data, load) {
      final all = [for (final a in data as List) Json.from(a)];
      if (all.isEmpty) return Pages([Nothing('Nothing prepared yet', 'Open a job and choose “Prepare application”, or let Shikra prepare the best five. Nothing is sent by that.', child: Do('Prepare the best 5', () => act<dynamic>(context, (s) => s.post('/prepare', {'best': 5}), (r) => 'Preparing ${plural((r['ids'] as List).length, 'application')}'), kind: Kind.main))]);
      final live = all.where((a) => a.s('state') != 'submitted' && (!a.yes('closed') || a.s('state') == 'unconfirmed')).toList()..sort((a, b) => b.n('score') - a.n('score'));
      bool at(Json a, List<String> s) => s.contains(a.s('state'));
      final open = live.where((a) => at(a, ['filled']) && a['open'] != false).toList(), shut = live.where((a) => at(a, ['filled']) && a['open'] == false).toList(), ready = live.where((a) => a.yes('ready') && a.s('way') == 'send' && at(a, ['prepared', 'stopped'])).toList();
      final rest = live.where((a) => !ready.contains(a)), wait = rest.where((a) => at(a, ['prepared']) && a.n('waits') > 0).toList(), fill = rest.where((a) => at(a, ['prepared']) && a.n('waits') == 0).toList(), unsure = rest.where((a) => at(a, ['unconfirmed'])).toList(), stopped = rest.where((a) => at(a, ['stopped'])).toList();
      final sent = all.where((a) => a.s('state') == 'submitted').toList(), closed = all.where((a) => a.yes('closed') && !at(a, ['submitted', 'unconfirmed'])).toList();
      final chosen = ready.where((a) => !_off.contains(a.n('id'))).toList();
      Widget part(String title, String note, List<Json> rows, {Widget? beside}) => Part(title, note: note, beside: beside, children: [Sheet([for (final a in rows) _row(context, a, load, ticked: identical(rows, ready) ? chosen.contains(a) : null)])]);
      return Pages([
        Text('${today.n('sent')} of at most ${today.n('cap')} sent today.', style: context.soft.copyWith(fontFeatures: numbers)),
        if (shikra.engine.s('problem').isNotEmpty) Say(shikra.engine.s('problem'), tone: Tone.no),
        if (ready.isNotEmpty) ...[
          Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            part('Ready to send', 'Every required question is answered from your facts or by you.', ready),
            const SizedBox(height: 12),
            Do('Send ${plural(chosen.length, 'application')}', chosen.isEmpty ? null : () => _send(context, chosen, load), icon: Icons.send_outlined, kind: Kind.main),
          ]),
        ],
        if (open.isNotEmpty) part('Open on your computer', 'Read them over and press Submit there. Shikra notices when the site confirms.', open),
        if (shut.isNotEmpty) part(shut.length == 1 ? 'Did you send this one?' : 'Did you send these?', shut.length == 1 ? 'Its window was closed before the site confirmed. Open it here and say so, or fill it again.' : 'Their windows were closed before the site confirmed. Open one here and say whether you sent it, or fill it again.', shut),
        if (unsure.isNotEmpty) part('May have gone through', 'The site never said so. Check your email, then open it here and say whether it was sent.', unsure),
        if (wait.isNotEmpty) part('Waiting for your answers', '', wait, beside: OutlinedButton(onPressed: () => widget.go(2), child: const Text('Answer'))),
        if (fill.isNotEmpty) part('Ready to fill', 'Shikra fills these on your computer, and you press Submit there.', fill),
        if (stopped.isNotEmpty) part('Stopped', '', stopped),
        if (sent.isNotEmpty) part('Sent', '', sent),
        if (closed.isNotEmpty) part('Closed before you applied', '', closed),
      ]);
    });
  }

  Future<void> _send(BuildContext context, List<Json> chosen, LoadState load) async {
    final names = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [for (final a in chosen) Padding(padding: const EdgeInsets.only(bottom: 10), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(a.s('title'), style: context.strong), Text(place(a), style: context.small)]))]);
    final yes = await sure(context, 'Send ${plural(chosen.length, 'application')}?', sending, 'Send ${chosen.length == 1 ? 'it' : 'them'}', more: names);
    if (!yes || !context.mounted) return;
    await act<dynamic>(context, (s) => s.post('/send', {'ids': [for (final a in chosen) a['id']]}), (r) {
      final no = Json.from(r).maps('refused');
      return '${plural((r['asked'] as List).length, 'application')} on the way${no.isEmpty ? '' : '. ${no.first.s('why')}'}';
    });
    await load.again();
  }

  Widget _row(BuildContext context, Json a, LoadState load, {bool? ticked}) {
    final sent = a.s('state') == 'submitted';
    return InkWell(
      onTap: () => openJob(context, a.s('job_id')),
      child: Padding(
        padding: EdgeInsets.fromLTRB(ticked == null ? 14 : 2, 10, 4, 10),
        child: Row(children: [
          if (ticked != null) Checkbox(value: ticked, semanticLabel: 'Send ${a.s('title')}', onChanged: (on) => setState(() => on! ? _off.remove(a.n('id')) : _off.add(a.n('id')))),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(a.s('title'), style: context.strong, maxLines: 2, overflow: TextOverflow.ellipsis),
              Text('${place(a)}${sent ? ', sent ${when(a.s('submitted_at'))}' : ''}', style: context.small, maxLines: 2, overflow: TextOverflow.ellipsis),
              if (a.s('why').isNotEmpty && !sent && a.s('state') != 'prepared') Padding(padding: const EdgeInsets.only(top: 4), child: Text(a.s('why'), style: context.soft.copyWith(color: context.tones.ink))),
              if (a.n('waits') > 0 && !sent) Padding(padding: const EdgeInsets.only(top: 6), child: Mark(plural(a.n('waits'), 'question'), tone: Tone.eye)),
              if (sent) Padding(padding: const EdgeInsets.only(top: 6), child: Mark(outcomes[a.s('status')] ?? 'Sent', tone: {'offer': Tone.ok, 'interview': Tone.blue}[a.s('status')] ?? Tone.quiet)),
            ]),
          ),
          const SizedBox(width: 10),
          Text('${a.n('score')}', style: context.head.copyWith(fontSize: 19, color: context.tones.edge, fontFeatures: numbers)),
          PopupMenuButton<String>(
            tooltip: 'More', icon: Icon(Icons.more_vert, color: context.tones.slate), color: context.tones.card,
            onSelected: (what) async {
              if (what == 'drop') {
                await act<dynamic>(context, (s) => s.call('DELETE', '/applications/${a['id']}'), (_) => 'Removed');
              } else {
                await act<dynamic>(context, (s) => s.post('/jobs/${a['job_id']}/status', {'status': what}), (_) => 'Noted');
              }
              await load.again();
            },
            itemBuilder: (_) => sent ? [for (final o in outcomes.entries) CheckedPopupMenuItem(value: o.key, checked: a.s('status') == o.key, child: Text(o.value))] : const [PopupMenuItem(value: 'drop', child: Text('Remove this application'))],
          ),
        ]),
      ),
    );
  }
}
