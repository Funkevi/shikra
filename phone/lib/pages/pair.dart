import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../link.dart';
import '../shikra.dart';
import '../theme.dart';
import '../widgets.dart';

/// Shown until this phone is paired with a computer.
class PairPage extends StatefulWidget {
  const PairPage({super.key});
  @override
  State<PairPage> createState() => _PairPageState();
}

class _PairPageState extends State<PairPage> {
  String _wrong = '';
  bool _busy = false;

  Future<void> _pair(PairCode? code) async {
    if (code == null || !mounted) return;
    setState(() { _busy = true; _wrong = ''; });
    final shikra = Room.read(context);
    try {
      await shikra.use(await pair(code, _name));
    } on Refused catch (e) {
      if (mounted) setState(() => _wrong = e.words);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  static String get _name => kIsWeb ? 'Phone' : Platform.isIOS ? 'iPhone' : 'Android phone';

  @override
  Widget build(BuildContext context) {
    final gone = Room.of(context).unpaired;
    Widget step(int n, String words) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(width: 26, child: Text('$n', style: context.head.copyWith(fontSize: 19, color: context.tones.edge, fontFeatures: numbers))),
        Expanded(child: Text(words, style: context.plain)),
      ]),
    );
    // the scanner turns the clock white, and this page has no bar on top that would turn it back
    return AnnotatedRegion(value: Theme.of(context).brightness == Brightness.dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark, child: Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(shrinkWrap: true, padding: const EdgeInsets.all(24), children: [
              Align(alignment: Alignment.centerLeft, child: ClipRRect(borderRadius: BorderRadius.circular(16), child: Image.asset('assets/icon.png', width: 64, height: 64, excludeFromSemantics: true))),
              const SizedBox(height: 20),
              Text('Pair with your computer', style: context.title),
              const SizedBox(height: 8),
              Text('Shikra works on your computer. This app shows what it found, takes your answers and lets you approve applications.', style: context.soft),
              const SizedBox(height: 18),
              step(1, 'Open Shikra on your computer, then Settings.'),
              step(2, 'Under “Your phone”, switch on “Let my phone in” and choose “Pair a phone”.'),
              step(3, 'Scan the code it shows. Both must be on the same network.'),
              const SizedBox(height: 18),
              if (gone) const Padding(padding: EdgeInsets.only(bottom: 14), child: Say('Your computer took this phone off its list.', tone: Tone.eye, more: 'Pair it again to go on.')),
              if (_wrong.isNotEmpty) Padding(padding: const EdgeInsets.only(bottom: 14), child: Say(_wrong, tone: Tone.no)),
              Do(_busy ? 'Pairing' : 'Scan the code', () async => _pair(await Navigator.of(context).push<PairCode>(MaterialPageRoute(builder: (_) => const ScanPage()))), icon: Icons.qr_code_scanner, kind: Kind.main, busy: _busy, wide: true),
              const SizedBox(height: 10),
              Do('Type it instead', _busy ? null : () async => _pair(await showModalBottomSheet<PairCode>(context: context, isScrollControlled: true, useSafeArea: true, builder: (_) => const TypeIt())), wide: true),
            ]),
          ),
        ),
      ),
    ));
  }
}

class ScanPage extends StatefulWidget {
  const ScanPage({super.key});
  @override
  State<ScanPage> createState() => _ScanPageState();
}

class _ScanPageState extends State<ScanPage> {
  bool _done = false;
  String _other = '';

  void _seen(BarcodeCapture found) {
    if (_done) return;
    for (final b in found.barcodes) {
      final code = PairCode.read(b.rawValue ?? '');
      if (code != null) {
        _done = true;
        Navigator.of(context).pop(code);
        return;
      }
    }
    if (found.barcodes.isNotEmpty && _other.isEmpty) setState(() => _other = 'That is not a code from Shikra.');
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: Colors.black,
    appBar: AppBar(backgroundColor: Colors.black, foregroundColor: Colors.white, title: const Text('Scan the code', style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700))),
    body: Column(children: [
      Expanded(
        child: MobileScanner(
          onDetect: _seen,
          errorBuilder: (context, error) => Center(
            child: Padding(
              padding: const EdgeInsets.all(28),
              child: Text(error.errorCode == MobileScannerErrorCode.permissionDenied ? 'Shikra may not use the camera. Allow it in your phone’s settings, or go back and type the code.' : 'The camera did not start. Go back and type the code instead.', textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 16, height: 1.4)),
            ),
          ),
        ),
      ),
      SafeArea(top: false, child: Padding(padding: const EdgeInsets.all(20), child: Text(_other.isEmpty ? 'Point the camera at the code on your computer’s screen.' : _other, textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 15)))),
    ]),
  );
}

class TypeIt extends StatefulWidget {
  const TypeIt({super.key});
  @override
  State<TypeIt> createState() => _TypeItState();
}

class _TypeItState extends State<TypeIt> {
  final _address = TextEditingController(), _port = TextEditingController(text: '8841'), _code = TextEditingController();
  bool _bad = false;

  @override
  void dispose() {
    for (final c in [_address, _port, _code]) {
      c.dispose();
    }
    super.dispose();
  }

  void _go() {
    final code = PairCode.typed(_address.text, _port.text, _code.text);
    code == null ? setState(() => _bad = true) : Navigator.of(context).pop(code);
  }

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: EdgeInsets.fromLTRB(20, 0, 20, 20 + MediaQuery.viewInsetsOf(context).bottom),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Type what your computer shows', style: context.head),
      const SizedBox(height: 14),
      Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Expanded(flex: 3, child: TextField(controller: _address, autofocus: true, keyboardType: TextInputType.url, textInputAction: TextInputAction.next, decoration: const InputDecoration(labelText: 'Address', hintText: '192.168.1.20'))),
        const SizedBox(width: 10),
        Expanded(flex: 2, child: TextField(controller: _port, keyboardType: TextInputType.number, textInputAction: TextInputAction.next, decoration: const InputDecoration(labelText: 'Port'))),
      ]),
      const SizedBox(height: 12),
      TextField(controller: _code, textCapitalization: TextCapitalization.characters, autocorrect: false, enableSuggestions: false, decoration: const InputDecoration(labelText: 'Code', hintText: 'ABCD-EFGH-2345'), onSubmitted: (_) => _go()),
      if (_bad) Padding(padding: const EdgeInsets.only(top: 12), child: Text('Look at the address and the code again. The code has twelve letters and digits.', style: context.soft.copyWith(color: context.tones.of(Tone.no).$1))),
      const SizedBox(height: 16),
      FilledButton(onPressed: _go, child: const Text('Pair')),
    ]),
  );
}
