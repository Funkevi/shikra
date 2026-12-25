import 'dart:async';

import 'package:flutter/material.dart';

import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';
import 'job.dart';
import 'today.dart';

const lists = {'fit': 'Fits you', 'unread': 'Not read yet', 'saved': 'Saved', 'stretch': 'A stretch', 'weak': 'Weak fits', 'hidden': 'Hidden', 'closed': 'Closed'};
const ways = {'': 'Any form', 'send': 'Shikra can send it', 'fill': 'You press Submit', 'hand': 'You apply by hand'};
const orders = {'score': 'Best first', 'newest': 'Newest first'};

class Jobs extends StatefulWidget {
  const Jobs({super.key});
  @override
  State<Jobs> createState() => _JobsState();
}

class _JobsState extends State<Jobs> {
  final _f = {'show': 'fit', 'q': '', 'role': '', 'level': '', 'place': '', 'how': '', 'sort': 'score'};
  final _words = TextEditingController(), _scroll = ScrollController();
  Timer? _wait;
  int _pages = 1;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_more && _scroll.position.extentAfter < 600) setState(() { _pages++; _more = false; });
    });
  }

  bool _more = false; // whether the list goes on after what is shown

  @override
  void dispose() {
    _wait?.cancel();
    _words.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _change(String key, String value) => setState(() {
    _f[key] = value;
    _pages = 1;
    if (_scroll.hasClients) _scroll.jumpTo(0);
  });

  Widget _filter(BuildContext context, String key, String title, Map<String, String> options, {String none = ''}) {
    final at = _f[key]!, on = at != none;
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: Material(
        color: on ? context.tones.warm : context.tones.card,
        shape: StadiumBorder(side: BorderSide(color: on ? context.tones.bar : context.tones.line)),
        child: InkWell(
          customBorder: const StadiumBorder(),
          onTap: () async {
            final got = await choose(context, title, options.keys.toList(), [at], name: (k) => options[k]!);
            if (got != null && got.isNotEmpty) _change(key, got.first);
          },
          child: Padding(padding: const EdgeInsets.fromLTRB(13, 9, 7, 9), child: Row(children: [Text(options[at] ?? at, style: context.soft.copyWith(color: context.tones.ink, fontWeight: FontWeight.w500)), Icon(Icons.expand_more, size: 19, color: context.tones.slate)])),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final query = Uri(queryParameters: {..._f, 'size': '${40 * _pages}'}).query, shikra = Room.of(context);
    return Load('/jobs?$query', told: true, builder: (context, data, _) {
      final d = Json.from(data), items = d.maps('items'), total = d.n('total');
      _more = d.n('page') < d.n('pages');
      Map<String, String> all(String none, List<String> names) => {'': none, for (final n in names) n: n == 'Not stated' ? 'Level not stated' : n};
      return CustomScrollView(controller: _scroll, physics: const AlwaysScrollableScrollPhysics(), slivers: [
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: TextField(
              controller: _words, textInputAction: TextInputAction.search,
              decoration: InputDecoration(hintText: 'Title, company or city', prefixIcon: const Icon(Icons.search), suffixIcon: _words.text.isEmpty ? null : IconButton(tooltip: 'Clear', icon: const Icon(Icons.close), onPressed: () { _words.clear(); _change('q', ''); })),
              onChanged: (v) { _wait?.cancel(); _wait = Timer(const Duration(milliseconds: 350), () => mounted ? _change('q', v) : null); },
              onTapOutside: (_) => FocusScope.of(context).unfocus(),
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal, padding: const EdgeInsets.only(left: 16, right: 8),
            child: Row(children: [
              _filter(context, 'show', 'Which jobs', lists, none: 'fit'),
              _filter(context, 'role', 'Kind of work', all('Any work', d.words('roles'))),
              _filter(context, 'level', 'Level', all('Any level', d.words('levels'))),
              _filter(context, 'place', 'Place', const {'': 'Anywhere', 'India': 'India', 'Remote': 'Remote'}),
              _filter(context, 'how', 'How to apply', ways),
              _filter(context, 'sort', 'Order', orders, none: 'score'),
            ]),
          ),
        ),
        SliverToBoxAdapter(child: Padding(padding: const EdgeInsets.fromLTRB(18, 14, 16, 8), child: Text(plural(total, 'job'), style: context.small.copyWith(fontFeatures: numbers)))),
        if (items.isEmpty)
          SliverToBoxAdapter(
            child: shikra.now?['last_search'] == null
                ? Nothing('No jobs yet', 'Shikra looks through an open index of about five million postings and the job boards of companies you name. The first search takes about two minutes.', child: Do('Search for jobs', () => act<dynamic>(context, (s) => s.post('/search')), kind: Kind.main, busy: shikra.running('search')))
                : Nothing('Nothing here', 'No job matches these filters.', child: OutlinedButton(onPressed: () { _words.clear(); setState(() { _f.updateAll((k, v) => k == 'show' ? 'fit' : k == 'sort' ? 'score' : ''); _pages = 1; }); }, child: const Text('Clear the filters'))),
          )
        else
          SliverPadding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 28),
            sliver: DecoratedSliver(
              decoration: BoxDecoration(color: context.tones.card, borderRadius: BorderRadius.circular(12), border: Border.all(color: context.tones.line)),
              sliver: SliverList.separated(itemCount: items.length, separatorBuilder: (_, _) => const Divider(), itemBuilder: (_, i) => Material(type: MaterialType.transparency, child: JobRow(items[i], key: ValueKey(items[i].s('id'))))),
            ),
          ),
        if (_more) const SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(bottom: 28), child: Center(child: SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2))))),
      ]);
    });
  }
}

/// Adds a posting by its address: typed here, or shared from the browser.
Future<void> addLink(BuildContext context, [String shared = '']) async {
  final found = RegExp(r'https?://\S+').firstMatch(shared)?.group(0) ?? '';
  final id = await showModalBottomSheet<String>(context: context, isScrollControlled: true, useSafeArea: true, builder: (_) => _AddLink(found));
  if (id != null && context.mounted) openJob(context, id);
}

class _AddLink extends StatefulWidget {
  const _AddLink(this.url);
  final String url;
  @override
  State<_AddLink> createState() => _AddLinkState();
}

class _AddLinkState extends State<_AddLink> {
  late final _url = TextEditingController(text: widget.url);
  String _wrong = '';

  @override
  void dispose() {
    _url.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    setState(() => _wrong = '');
    try {
      final got = await Room.read(context).post('/jobs/add', {'url': _url.text.trim()});
      if (mounted) Navigator.pop(context, Json.from(got).s('id'));
    } catch (e) {
      if (mounted) setState(() => _wrong = '$e');
    }
  }

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Add a posting you found', style: context.head),
      const SizedBox(height: 4),
      Text('The address of the job on the company’s own page. Your computer reads it, scores it and can fill its form.', style: context.soft),
      const SizedBox(height: 14),
      TextField(controller: _url, autofocus: widget.url.isEmpty, keyboardType: TextInputType.url, decoration: const InputDecoration(hintText: 'https://jobs.lever.co/company/…'), minLines: 1, maxLines: 4),
      if (_wrong.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 12), child: Say(_wrong, tone: Tone.no)),
      const SizedBox(height: 14),
      Do('Add job', _add, kind: Kind.main),
    ]),
  );
}
