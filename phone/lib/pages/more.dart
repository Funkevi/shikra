import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';

const version = '0.1.1';

/// The computer this phone is paired with, what is still to set up there, and your projects.
class More extends StatelessWidget {
  const More({super.key});

  @override
  Widget build(BuildContext context) {
    final shikra = Room.of(context), link = shikra.link;
    if (link == null) return const Scaffold();
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: Pages([
        Part('Your computer', children: [
          Sheet([
            Row(children: [
              Icon(Icons.computer, color: context.tones.slate), const SizedBox(width: 12),
              Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(link.computer.isEmpty ? 'Paired' : link.computer, style: context.strong), Text(link.addresses.first, style: context.small)])),
              Mark(shikra.lost.isEmpty ? 'Connected' : 'No answer', tone: shikra.lost.isEmpty ? Tone.ok : Tone.no),
            ]),
          ]),
          const SizedBox(height: 10),
          Wrap(spacing: 8, runSpacing: 8, children: [
            Do('Change its address', () => showModalBottomSheet<void>(context: context, isScrollControlled: true, useSafeArea: true, builder: (_) => const _Address())),
            Do('Unpair this phone', () async {
              if (!await sure(context, 'Unpair this phone?', 'It forgets your computer and can no longer see your jobs. Nothing on your computer is deleted.', 'Unpair', no: 'Keep it')) return;
              if (context.mounted) Navigator.of(context).popUntil((r) => r.isFirst);
              await shikra.forget();
            }, kind: Kind.bare),
          ]),
        ]),
        Sheet([InkWell(onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const Projects())), child: Padding(padding: const EdgeInsets.fromLTRB(14, 14, 10, 14), child: Row(children: [Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text('Your projects', style: context.strong), Text('What Shikra read from your GitHub', style: context.small)])), Icon(Icons.chevron_right, color: context.tones.slate)])))]),
        Part('Light or dark', children: [
          ValueListenableBuilder(
            valueListenable: shikra.look,
            builder: (_, look, _) => Wrap(spacing: 8, runSpacing: 8, children: [for (final (mode, name) in const [(ThemeMode.system, 'Same as this phone'), (ThemeMode.light, 'Light'), (ThemeMode.dark, 'Dark')]) Pick(name, look == mode, () => shikra.wear(mode))]),
          ),
        ]),
        SizedBox(
          child: Load('/setup', pull: false, builder: (context, data, _) => Part('Set up on your computer', children: [
            Sheet([
              for (final s in [for (final x in data as List) Json.from(x)])
                Row(crossAxisAlignment: CrossAxisAlignment.start, children: [Icon(s.yes('done') ? Icons.check_circle_outline : Icons.error_outline, size: 20, color: context.tones.of(s.yes('done') ? Tone.ok : Tone.eye).$1), const SizedBox(width: 10), Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(s.s('title'), style: context.strong), Text(s.s('words'), style: context.small)]))]),
            ]),
          ])),
        ),
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Shikra for the phone $version${shikra.now == null ? '' : ', with Shikra ${shikra.now!.s('version')} on your computer'}. This phone talks to your computer only, over an encrypted line, and keeps nothing but its pass.', style: context.small),
          Do('Licences', () => showLicensePage(context: context, applicationName: 'Shikra', applicationVersion: version), kind: Kind.bare),
        ]),
      ]),
    );
  }
}

class _Address extends StatefulWidget {
  const _Address();
  @override
  State<_Address> createState() => _AddressState();
}

class _AddressState extends State<_Address> {
  late final _address = TextEditingController(text: Room.read(context).link?.addresses.first), _port = TextEditingController(text: '${Room.read(context).link?.port}');
  bool _bad = false;

  @override
  void dispose() {
    _address.dispose();
    _port.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Where is your computer now?', style: context.head),
      const SizedBox(height: 4),
      Text('Shikra shows its address under Settings, “Pair a phone”. The phone still accepts your own computer only.', style: context.soft),
      const SizedBox(height: 14),
      Row(children: [
        Expanded(flex: 3, child: TextField(controller: _address, autofocus: true, keyboardType: TextInputType.url, decoration: const InputDecoration(labelText: 'Address'))),
        const SizedBox(width: 10),
        Expanded(flex: 2, child: TextField(controller: _port, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Port'))),
      ]),
      if (_bad) Padding(padding: const EdgeInsets.only(top: 12), child: Text('That is not an address.', style: context.soft.copyWith(color: context.tones.of(Tone.no).$1))),
      const SizedBox(height: 16),
      FilledButton(
        onPressed: () {
          final at = _address.text.trim(), port = int.tryParse(_port.text.trim()) ?? 0;
          if (!RegExp(r'^[A-Za-z0-9.-]+$').hasMatch(at) || port < 1 || port > 65535) return setState(() => _bad = true);
          Room.read(context).moved(at, port);
          Navigator.pop(context);
        },
        child: const Text('Use this address'),
      ),
    ]),
  );
}

class Projects extends StatelessWidget {
  const Projects({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Your projects')),
    body: Load('/projects', builder: (context, data, _) {
      final d = Json.from(data), all = d.maps('items')..sort((a, b) => ((b['quality'] as num) - (a['quality'] as num)).sign.toInt());
      if (all.isEmpty) return const Pages([Nothing('No projects yet', 'Connect your GitHub in Shikra on your computer, under Projects.')]);
      return Pages([
        Text('${plural(all.length, 'project')} read from ${d.s('user')}. For each job Shikra shows the ones that prove most of what it asks for.', style: context.soft),
        Sheet([
          for (final p in all)
            InkWell(
              onTap: p.s('url').startsWith('https://') ? () => launchUrl(Uri.parse(p.s('url')), mode: LaunchMode.externalApplication) : null,
              child: Opacity(
                opacity: p.yes('hidden') ? .5 : 1,
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Row(children: [Expanded(child: Text(p.s('title'), style: context.strong)), Bars(100 * ((p['quality'] as num?) ?? 0), width: 38, height: 9)]),
                    if (p.s('description').isNotEmpty) Padding(padding: const EdgeInsets.only(top: 2), child: Text(p.s('description'), style: context.small, maxLines: 3, overflow: TextOverflow.ellipsis)),
                    const SizedBox(height: 8),
                    Wrap(spacing: 5, runSpacing: 5, children: [if (p.yes('hidden')) const Mark('Hidden', tone: Tone.eye), for (final s in p.maps('skills').take(6)) s.n('level') == 3 ? Mark(s.s('name'), tone: Tone.warm) : Mark(s.s('name'), bare: true)]),
                  ]),
                ),
              ),
            ),
        ]),
        Text('Filled: seen in the code itself. Outlined: only named, in the README for one.', style: context.small),
      ]);
    }),
  );
}
