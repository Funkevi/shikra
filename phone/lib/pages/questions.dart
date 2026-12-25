import 'package:flutter/material.dart';

import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';
import 'job.dart';

const _parts = [('needs', 'These need you', 'A fact Shikra does not know, or your own words.'), ('draft', 'Drafts to check', 'Shikra is not sure of these. Correct them or say they are right.'), ('consent', 'To agree to', 'Read the company’s text on its form first. Shikra never agrees for you.')];

/// What your forms still ask. One answer serves every form that asks the same.
class Questions extends StatelessWidget {
  const Questions({super.key, required this.go});
  final void Function(int page) go;
  @override
  Widget build(BuildContext context) => Load('/questions', told: true, builder: (context, data, load) {
    final all = [for (final q in data as List) Json.from(q)];
    if (all.isEmpty) return Pages([Nothing('Nothing waits for you', 'When a form asks something that Shikra cannot answer from your facts, the question comes here.', child: OutlinedButton(onPressed: () => go(1), child: const Text('Find a job to apply to')))]);
    return Pages([
      Text('Answer once, and every form that asks the same gets it, now and later.', style: context.soft),
      for (final (state, title, note) in _parts)
        if (all.any((q) => q.s('state') == state)) Part(title, note: note, children: [Sheet([for (final q in all.where((q) => q.s('state') == state)) _One(q, load.again, key: ValueKey(q.s('key')))])]),
    ]);
  });
}

class _One extends StatefulWidget {
  const _One(this.q, this.done, {super.key});
  final Json q;
  final Future<void> Function() done;
  @override
  State<_One> createState() => _OneState();
}

class _OneState extends State<_One> {
  late Object? value = widget.q['value'];

  @override
  Widget build(BuildContext context) {
    final q = widget.q, asked = q.maps('asked'), names = {for (final a in asked) a.s('company').isEmpty ? a.s('title') : a.s('company')}.toList();
    final same = q.s('state') == 'draft' && '$value' == '${q['value']}';
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(q.s('label'), style: context.strong),
      const SizedBox(height: 3),
      InkWell(onTap: () => openJob(context, asked.first.s('job')), child: Text('Asked by ${names.take(3).join(', ')}${names.length > 3 ? ' and ${plural(names.length - 3, 'other')}' : ''}${q.s('source').isEmpty ? '' : '. ${cap(q.s('source'))}'}', style: context.small)),
      const SizedBox(height: 10),
      Answer({...q, 'value': value}, (v) => setState(() => value = v)),
      const SizedBox(height: 10),
      Row(children: [
        Do(same ? 'This is right' : 'Save', blank(value) ? null : () async {
          await act<dynamic>(context, (s) => s.post('/questions', {'key': q['key'], 'value': value}), (_) => 'Saved');
          await widget.done();
        }, kind: blank(value) ? Kind.plain : Kind.main),
        const SizedBox(width: 12),
        if (q.yes('own') && q.s('state') != 'consent') Expanded(child: Text('Used for this company only', style: context.small)),
      ]),
    ]);
  }
}
