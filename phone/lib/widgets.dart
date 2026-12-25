/// The pieces every page is made of.
library;

import 'dart:async';

import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'link.dart';
import 'shikra.dart';
import 'theme.dart';

/// The measure of a fit: the bars on the bird's breast.
class Bars extends StatelessWidget {
  const Bars(this.n, {super.key, this.verdict = '', this.width = 48, this.height = 10});
  final num n;
  final String verdict;
  final double width, height;
  @override
  Widget build(BuildContext context) => ExcludeSemantics(child: CustomPaint(size: Size(width, height), painter: _Bars(n / 100, verdict == 'stretch' || verdict == 'skip' ? context.tones.barLow : context.tones.bar, context.tones.track)));
}

class _Bars extends CustomPainter {
  _Bars(this.part, this.on, this.off);
  final double part;
  final Color on, off;
  @override
  void paint(Canvas canvas, Size size) {
    for (var x = 0.0; x + 3 <= size.width + .1; x += 5) {
      canvas.drawRect(Rect.fromLTWH(x, 0, 3, size.height), Paint()..color = x + 1.5 <= size.width * part ? on : off);
    }
  }

  @override
  bool shouldRepaint(_Bars old) => old.part != part || old.on != on || old.off != off;
}

class Mark extends StatelessWidget {
  const Mark(this.words, {super.key, this.tone = Tone.quiet, this.bare = false});
  final String words;
  final Tone tone;
  final bool bare;
  @override
  Widget build(BuildContext context) {
    final (ink, back) = tone == Tone.eye ? (context.tones.accentInk, context.tones.accent) : context.tones.of(tone);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
      decoration: BoxDecoration(color: bare ? null : back, border: Border.all(color: bare ? context.tones.line : back), borderRadius: BorderRadius.circular(6)),
      child: Text(words, style: TextStyle(fontSize: 12, height: 1.35, fontWeight: FontWeight.w600, color: ink)),
    );
  }
}

/// Words that stand out: good, to look at, refused, or going on.
class Say extends StatelessWidget {
  const Say(this.words, {super.key, this.tone = Tone.quiet, this.more = '', this.quote = '', this.children = const []});
  final String words, more, quote;
  final Tone tone;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) {
    final (ink, back) = context.tones.of(tone);
    final icon = switch (tone) { Tone.ok => Icons.check_circle_outline, Tone.eye => Icons.error_outline, Tone.no => Icons.block, _ => Icons.info_outline };
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(12, 11, 14, 12),
      decoration: BoxDecoration(color: back, borderRadius: BorderRadius.circular(10), border: tone == Tone.eye ? Border.all(color: context.tones.accent, width: 1.4) : null),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Padding(padding: const EdgeInsets.only(top: 1), child: Icon(icon, size: 19, color: tone == Tone.eye ? context.tones.edge : ink)),
        const SizedBox(width: 10),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(words, style: more.isEmpty && quote.isEmpty && children.isEmpty ? context.plain : context.strong),
            if (more.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 3), child: Text(more, style: context.soft)),
            if (quote.isNotEmpty)
              Container(
                margin: const EdgeInsets.only(top: 6), padding: const EdgeInsets.only(left: 9),
                decoration: BoxDecoration(border: Border(left: BorderSide(color: ink, width: 2))),
                child: Text(cap(quote), style: context.soft),
              ),
            if (children.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 9), child: Wrap(spacing: 8, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: children)),
          ]),
        ),
      ]),
    );
  }
}

/// A white sheet with rows on it.
class Sheet extends StatelessWidget {
  const Sheet(this.rows, {super.key, this.pad = const EdgeInsets.symmetric(horizontal: 14, vertical: 12), this.lines = true});
  final List<Widget> rows;
  final EdgeInsets pad;
  final bool lines;
  @override
  Widget build(BuildContext context) => Material(
    color: context.tones.card, clipBehavior: Clip.antiAlias,
    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12), side: BorderSide(color: context.tones.line)),
    child: Padding(
      padding: EdgeInsets.symmetric(vertical: lines ? 0 : pad.top), // without lines the rows stand closer, and the edge does not
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        for (final (i, row) in rows.indexed) ...[if (i > 0 && lines) const Divider(), row is InkWell || row is Plain ? row : Padding(padding: pad, child: row)],
      ]),
    ),
  );
}

/// A row that brings its own distance to the edge.
class Plain extends StatelessWidget {
  const Plain(this.child, {super.key});
  final Widget child;
  @override
  Widget build(BuildContext context) => child;
}

class Part extends StatelessWidget {
  const Part(this.title, {super.key, this.note = '', this.beside, required this.children});
  final String title, note;
  final Widget? beside;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
    Row(children: [
      Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Semantics(header: true, child: Text(title, style: context.head)), if (note.isNotEmpty) Text(note, style: context.small)])),
      if (beside != null) ...[const SizedBox(width: 10), beside!],
    ]),
    const SizedBox(height: 10),
    ...children,
  ]);
}

/// A list that scrolls, with the same distances everywhere.
class Pages extends StatelessWidget {
  const Pages(this.parts, {super.key, this.gap = 24, this.controller});
  final List<Widget> parts;
  final double gap;
  final ScrollController? controller;
  @override
  Widget build(BuildContext context) => ListView.separated(controller: controller, physics: const AlwaysScrollableScrollPhysics(), padding: const EdgeInsets.fromLTRB(16, 8, 16, 32), itemCount: parts.length, separatorBuilder: (_, _) => SizedBox(height: gap), itemBuilder: (_, i) => parts[i]);
}

class Nothing extends StatelessWidget {
  const Nothing(this.title, this.words, {super.key, this.child});
  final String title, words;
  final Widget? child;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(24, 56, 24, 24),
    child: Column(children: [Text(title, style: context.head, textAlign: TextAlign.center), const SizedBox(height: 6), Text(words, style: context.soft, textAlign: TextAlign.center), if (child != null) Padding(padding: const EdgeInsets.only(top: 16), child: child)]),
  );
}

void toast(BuildContext context, String words, {bool bad = false}) => _toast(ScaffoldMessenger.of(context), cap(words), bad);
void _toast(ScaffoldMessengerState bar, String words, bool bad) => bar
  ..hideCurrentSnackBar()
  ..showSnackBar(SnackBar(content: Text(words), duration: Duration(seconds: bad ? 7 : 3)));

/// Does something on the computer and says how it went. Null when it was refused.
Future<T?> act<T>(BuildContext context, Future<T> Function(Shikra shikra) work, [String Function(T done)? said]) async {
  final bar = ScaffoldMessenger.of(context), shikra = Room.read(context);
  try {
    final done = await work(shikra);
    final words = said?.call(done) ?? '';
    if (words.isNotEmpty) _toast(bar, cap(words), false);
    unawaited(shikra.poll());
    return done;
  } on Refused catch (e) {
    _toast(bar, cap(e.words), true);
    return null;
  }
}

enum Kind { main, plain, bare }

/// A button that shows it is at work until its work is done.
class Do extends StatefulWidget {
  const Do(this.words, this.work, {super.key, this.icon, this.kind = Kind.plain, this.busy = false, this.wide = false});
  final String words;
  final FutureOr<void> Function()? work;
  final IconData? icon;
  final Kind kind;
  final bool busy, wide;
  @override
  State<Do> createState() => _DoState();
}

class _DoState extends State<Do> {
  bool _on = false;
  Future<void> _go() async {
    if (_on) return;
    setState(() => _on = true);
    try {
      await widget.work!();
    } finally {
      if (mounted) setState(() => _on = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final busy = _on || widget.busy, tap = widget.work == null || busy ? null : _go;
    final icon = busy ? const SizedBox.square(dimension: 16, child: CircularProgressIndicator(strokeWidth: 2)) : widget.icon == null ? null : Icon(widget.icon, size: 19);
    final words = Text(widget.words, textAlign: TextAlign.center);
    final button = switch (widget.kind) {
      Kind.main => icon == null ? FilledButton(onPressed: tap, child: words) : FilledButton.icon(onPressed: tap, icon: icon, label: words),
      Kind.plain => icon == null ? OutlinedButton(onPressed: tap, child: words) : OutlinedButton.icon(onPressed: tap, icon: icon, label: words),
      Kind.bare => icon == null ? TextButton(onPressed: tap, child: words) : TextButton.icon(onPressed: tap, icon: icon, label: words),
    };
    return widget.wide ? SizedBox(width: double.infinity, child: button) : button;
  }
}

/// Loads something, keeps showing the old while the new comes, and loads again when something changed on the computer.
class Load extends StatefulWidget {
  const Load(this.path, {super.key, required this.builder, this.pull = true, this.told = false});
  final String path;
  final bool pull, told; // told: the page around it says already when the computer does not answer
  final Widget Function(BuildContext context, dynamic data, LoadState load) builder;
  @override
  State<Load> createState() => LoadState();
}

class LoadState extends State<Load> {
  dynamic data;
  String error = '', _beat = '\u0000', _path = '';
  int _turn = 0;
  bool _lost = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final room = Room.of(context), back = _lost && room.lost.isEmpty;
    _lost = room.lost.isNotEmpty;
    if (back && error.isNotEmpty) again(); // the computer answers again
    _look(room.beat);
  }

  @override
  void didUpdateWidget(Load oldWidget) {
    super.didUpdateWidget(oldWidget);
    _look(_beat);
  }

  void _look(String beat) {
    if (beat == _beat && widget.path == _path) return;
    _beat = beat;
    _path = widget.path;
    again();
  }

  Future<void> again() async {
    final mine = ++_turn;
    try {
      final got = await Room.read(context).get(widget.path);
      if (mounted && mine == _turn) setState(() { data = got; error = ''; });
    } on Refused catch (e) {
      if (mounted && mine == _turn) setState(() => error = cap(e.words));
    }
  }

  void set(dynamic to) => setState(() {
    _turn++;
    data = to;
  });

  @override
  Widget build(BuildContext context) {
    if (data == null) {
      if (error.isEmpty) return const Center(child: Padding(padding: EdgeInsets.all(40), child: CircularProgressIndicator()));
      return widget.told && _lost ? const SizedBox() : Pages([Say(error, tone: Tone.no, children: [Do('Try again', again)])]);
    }
    final page = widget.builder(context, data, this);
    return widget.pull ? RefreshIndicator(onRefresh: again, color: context.tones.edge, child: page) : page;
  }
}

/// A little of the page before the part that matters, so that its heading shows.
double _above(double from) => from > .025 ? from - .025 : 0;

/// A picture that lies on the computer. A tap opens it large.
class Shot extends StatefulWidget {
  const Shot(this.path, {super.key, required this.about, this.from = 0, this.height});
  final String path, about;
  final double from; // how far down the interesting part begins
  final double? height;
  @override
  State<Shot> createState() => _ShotState();
}

class _ShotState extends State<Shot> {
  late Future<(Uint8List, double)> _got = _get();

  /// The picture, and how tall it is for its width.
  Future<(Uint8List, double)> _get() async {
    final data = await Room.read(context).picture(widget.path);
    final about = await ui.ImageDescriptor.encoded(await ui.ImmutableBuffer.fromUint8List(data));
    final tall = about.height / about.width;
    about.dispose();
    return (data, tall);
  }

  @override
  void didUpdateWidget(Shot old) {
    super.didUpdateWidget(old);
    if (old.path != widget.path) _got = _get();
  }

  @override
  Widget build(BuildContext context) => FutureBuilder(
    future: _got,
    builder: (context, shot) {
      if (shot.hasError) return Text('${shot.error}', style: context.small);
      if (!shot.hasData) return SizedBox(height: widget.height ?? 200, child: const Center(child: CircularProgressIndicator()));
      final (data, tall) = shot.data!;
      final picture = AspectRatio(aspectRatio: 1 / tall, child: Image.memory(data, semanticLabel: widget.about, fit: BoxFit.fill, gaplessPlayback: true));
      return Material(
        color: Colors.white, clipBehavior: Clip.antiAlias, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8), side: BorderSide(color: context.tones.line)),
        child: InkWell(
          onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(fullscreenDialog: true, builder: (_) => _Large(data, tall, widget.about, widget.from))),
          child: widget.height == null ? picture : SizedBox(height: widget.height, child: ClipRect(child: OverflowBox(alignment: Alignment.topCenter, maxHeight: double.infinity, child: FractionalTranslation(translation: Offset(0, -_above(widget.from)), child: picture)))),
        ),
      );
    },
  );
}

/// The whole picture: opens where it matters, and two taps or two fingers bring it closer.
class _Large extends StatefulWidget {
  const _Large(this.data, this.tall, this.about, this.from);
  final Uint8List data;
  final double tall, from;
  final String about;
  @override
  State<_Large> createState() => _LargeState();
}

class _LargeState extends State<_Large> {
  final _view = TransformationController();
  late final double _wide = MediaQuery.sizeOf(context).width;
  late final _scroll = ScrollController(initialScrollOffset: _above(widget.from) * widget.tall * _wide);
  Offset _at = Offset.zero;

  @override
  void dispose() {
    _view.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _closer() {
    const times = 2.4;
    _view.value = _view.value.getMaxScaleOnAxis() > 1.05 ? Matrix4.identity() : (Matrix4.translationValues(-_at.dx * (times - 1), -_at.dy * (times - 1), 0)..multiply(Matrix4.diagonal3Values(times, times, 1)));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: Colors.white,
    appBar: AppBar(backgroundColor: Colors.white, foregroundColor: Colors.black87, title: Text(widget.about, style: const TextStyle(color: Colors.black87, fontSize: 16, fontWeight: FontWeight.w600)), systemOverlayStyle: SystemUiOverlayStyle.dark),
    body: GestureDetector(
      onDoubleTapDown: (d) => _at = d.localPosition, onDoubleTap: _closer,
      child: InteractiveViewer(transformationController: _view, maxScale: 6, child: SingleChildScrollView(controller: _scroll, child: Image.memory(widget.data, semanticLabel: widget.about, fit: BoxFit.fill, width: _wide, height: widget.tall * _wide))),
    ),
  );
}

// ------------------------------------------------------------------ answers
/// One choice as a pill, as wide as its words.
class Pick extends StatelessWidget {
  const Pick(this.words, this.on, this.tap, {super.key, this.many = false});
  final String words;
  final bool on, many;
  final VoidCallback tap;
  @override
  Widget build(BuildContext context) {
    final t = context.tones;
    return Semantics(
      checked: many ? on : null, selected: many ? null : on, button: true, inMutuallyExclusiveGroup: !many,
      child: Material(
        color: on ? t.warm : t.card,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(9), side: BorderSide(color: on ? t.bar : t.line, width: on ? 1.4 : 1)),
        child: InkWell(
          borderRadius: BorderRadius.circular(9), onTap: tap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 11),
            child: Row(mainAxisSize: MainAxisSize.min, children: [
              if (many) Padding(padding: const EdgeInsets.only(right: 8), child: Icon(on ? Icons.check_box : Icons.check_box_outline_blank, size: 19, color: on ? t.edge : t.faint)),
              Flexible(child: Text(words, style: context.plain.copyWith(height: 1.3, color: on ? t.warmInk : t.ink, fontWeight: on ? FontWeight.w600 : FontWeight.w400))),
            ]),
          ),
        ),
      ),
    );
  }
}

bool blank(Object? v) => v == null || v == '' || v == false || (v is List && v.isEmpty);
String shown(Object? v) => switch (v) { null => '', final List l => l.join(', '), 'cv' => 'The CV for this job', 'letter' => 'Your letter', true => 'Yes', _ => '$v' };

/// The box for one question, of the kind its form has. Says what you chose or wrote when you are done with it.
class Answer extends StatefulWidget {
  const Answer(this.q, this.set, {super.key});
  final Json q;
  final void Function(Object? value) set;
  @override
  State<Answer> createState() => _AnswerState();
}

class _AnswerState extends State<Answer> {
  late Object? value = widget.q['value'];
  late final _text = TextEditingController(text: value is String ? value as String : '');
  final _focus = FocusNode();
  Object? _said;

  @override
  void initState() {
    super.initState();
    _said = value;
    _focus.addListener(() {
      if (!_focus.hasFocus) _say();
    });
  }

  @override
  void didUpdateWidget(Answer old) {
    super.didUpdateWidget(old);
    final now = widget.q['value'];
    if ('$now' != '${old.q['value']}' && !_focus.hasFocus) {
      _said = value = now;
      if (now is String && now != _text.text) _text.text = now;
    }
  }

  @override
  void dispose() {
    _text.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _say() {
    if ('$value' == '$_said') return;
    _said = value;
    widget.set(value);
  }

  void _choose(Object? v) {
    setState(() => value = v);
    _say();
  }

  @override
  Widget build(BuildContext context) {
    final q = widget.q, kind = q.s('kind');
    final options = q.words('options').isNotEmpty ? q.words('options') : kind == 'yesno' ? ['Yes', 'No'] : <String>[];
    if (kind == 'file') return Text(switch (q['value']) { 'cv' => 'The CV made for this job.', 'letter' => 'Your letter for this job, as a PDF.', _ => 'Add this file yourself on the computer when the form is filled.' }, style: context.soft);
    if (kind == 'tick') return Pick('I agree', value == true || value == 'Yes', () => _choose(value == true || value == 'Yes' ? '' : 'Yes'), many: true);
    if (options.isNotEmpty) {
      final many = kind == 'many', have = value is List ? [for (final x in value as List) '$x'] : blank(value) ? <String>[] : ['$value'];
      void flip(String o) => _choose(!many ? o : have.contains(o) ? (have..remove(o)) : [...have, o]);
      if (options.length <= 7) return Wrap(spacing: 8, runSpacing: 8, children: [for (final o in options) Pick(o, have.contains(o), () => flip(o), many: many)]);
      return InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: () async {
          final got = await choose(context, q.s('label'), options, have, many: many);
          if (got != null) _choose(many ? got : got.firstOrNull ?? '');
        },
        child: InputDecorator(decoration: const InputDecoration(suffixIcon: Icon(Icons.expand_more)), child: Text(have.isEmpty ? 'Choose${many ? '' : ' one'}' : have.join(', '), style: have.isEmpty ? context.plain.copyWith(color: context.tones.faint) : context.plain)),
      );
    }
    final long = kind == 'long';
    return TextField(
      controller: _text, focusNode: _focus, minLines: long ? 3 : 1, maxLines: long ? 12 : 1, style: context.plain,
      keyboardType: switch (kind) { 'long' => TextInputType.multiline, 'email' => TextInputType.emailAddress, 'phone' => TextInputType.phone, 'url' => TextInputType.url, 'number' => const TextInputType.numberWithOptions(decimal: true), 'date' => TextInputType.datetime, _ => TextInputType.text },
      textCapitalization: long ? TextCapitalization.sentences : TextCapitalization.none, textInputAction: long ? TextInputAction.newline : TextInputAction.done,
      decoration: InputDecoration(hintText: kind == 'date' ? 'YYYY-MM-DD' : null),
      onChanged: (v) => value = v, onSubmitted: (_) => _say(), onTapOutside: (_) => _focus.unfocus(),
    );
  }
}

/// A long list of choices, with a box to narrow it down.
Future<List<String>?> choose(BuildContext context, String title, List<String> options, List<String> have, {bool many = false, String Function(String)? name}) => showModalBottomSheet<List<String>>(
  context: context, isScrollControlled: true, useSafeArea: true,
  builder: (context) {
    var words = '';
    final chosen = [...have];
    final said = name ?? (o) => o;
    return StatefulBuilder(
      builder: (context, draw) {
        final left = [for (final o in options) if (said(o).toLowerCase().contains(words.toLowerCase())) o];
        return Padding(
          padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Padding(padding: const EdgeInsets.fromLTRB(18, 0, 18, 10), child: Text(title, style: context.head)),
            if (options.length > 12) Padding(padding: const EdgeInsets.fromLTRB(16, 0, 16, 8), child: TextField(decoration: const InputDecoration(hintText: 'Search', prefixIcon: Icon(Icons.search)), onChanged: (v) => draw(() => words = v))),
            Flexible(
              child: ListView.builder(
                shrinkWrap: true, itemCount: left.length, padding: const EdgeInsets.only(bottom: 14),
                itemBuilder: (context, i) => ListTile(
                  title: Text(said(left[i]), style: context.plain), selected: chosen.contains(left[i]),
                  trailing: chosen.contains(left[i]) ? Icon(Icons.check, color: context.tones.edge) : null,
                  onTap: () => many ? draw(() => chosen.contains(left[i]) ? chosen.remove(left[i]) : chosen.add(left[i])) : Navigator.pop(context, [left[i]]),
                ),
              ),
            ),
            if (many) SafeArea(child: Padding(padding: const EdgeInsets.fromLTRB(16, 0, 16, 14), child: FilledButton(onPressed: () => Navigator.pop(context, chosen), child: const Text('Done')))),
          ]),
        );
      },
    );
  },
);

/// Asks before something that cannot be taken back.
Future<bool> sure(BuildContext context, String title, String words, String yes, {String no = 'Not yet', Widget? more}) async =>
    await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title), content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [?more, Text(words, style: context.soft)])),
        actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: Text(no)), FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(yes))],
      ),
    ) ??
    false;
