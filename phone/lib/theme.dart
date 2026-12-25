import 'package:flutter/material.dart';

/// Blue, orange and white: every shade for light and for dark, the same as in web/app.css on the computer (tests/test_look.py compares them).
/// Blue is the frame, the words and the links. Orange is where you are, what you chose, what you press, what needs you, and how well a job fits.
enum Shade {
  paper(0xFFFFFFFF, 0xFF0F2252), card(0xFFFFFFFF, 0xFF17306E), sunk(0xFFE2F0FF, 0xFF24458F), line(0xFFC3DCFB, 0xFF3358A5),
  ink(0xFF12285C, 0xFFF2F7FF), slate(0xFF3F5B94, 0xFFC3D6F9), faint(0xFF4C6696, 0xFFADC5F0),
  accent(0xFFFF8A1F, 0xFFFF9D3F), accentInk(0xFF0F2352, 0xFF0F2352), edge(0xFFE55F00, 0xFFFF9D3F),
  blue(0xFF1259D8, 0xFFA6D0FF), blueSoft(0xFFDFEAFF, 0xFF214A95), bar(0xFFE55F00, 0xFFFFA24A), barLow(0xFF7D97C4, 0xFF9DB8E6), track(0xFFFFEBD8, 0xFF35589F),
  warm(0xFFFFEEDB, 0xFF24458F), warmInk(0xFFA34200, 0xFFFFCF9C), eye(0xFFA34200, 0xFFFFD9AD), eyeSoft(0xFFFFE9CF, 0xFF24458F), ok(0xFF0064A8, 0xFFB0E0FF), okSoft(0xFFD3EEFF, 0xFF0F4F86), no(0xFFB92B00, 0xFFFFC9B8), noSoft(0xFFFFE0D4, 0xFF86341B),
  menu(0xFF1766E8, 0xFF1B49B8), menuOn(0xFFFF9A2E, 0xFFFF9D3F), menuInk(0xFF0F2352, 0xFF0F2352), menuSoft(0xFFEEF5FF, 0xFFDFEAFF), menuIcon(0xFFFFC670, 0xFFFFB459), mark(0xFFFFA03A, 0xFFFF9D3F), markInk(0xFF0F2352, 0xFF0F2352),
  sky(0xFFBFE0FF, 0xFF1D4FC0), skyLow(0xFFEAF5FF, 0xFF17306E), dusk(0xFFFFE0BD, 0xFF17306E), hill(0xFFFF9D3F, 0xFFF08A2C), hillFar(0xFFFFC48A, 0xFFC4641A), sun(0xFFFF9A2E, 0x00000000), glow(0xFFFFF4DF, 0xFF3F6FDC), moon(0x00000000, 0xFFFFF1CF), star(0x00000000, 0xFFFFE9BD), cloud(0xFFFFFFFF, 0xFF3A68CF), cloudFar(0xFFF6FBFF, 0xFF2B56B8), hawk(0xFF1766E8, 0xFFA9D0FF), hawkBar(0xFFFFFFFF, 0xFF1D4FC0);

  const Shade(this.light, this.dark);
  final int light, dark;
}

class Tones extends ThemeExtension<Tones> {
  const Tones._(this._dark);
  final bool _dark;
  static const light = Tones._(false), dark = Tones._(true);
  Color _of(Shade s) => Color(_dark ? s.dark : s.light);

  Color get paper => _of(Shade.paper);
  Color get card => _of(Shade.card);
  Color get sunk => _of(Shade.sunk);
  Color get line => _of(Shade.line);
  Color get ink => _of(Shade.ink);
  Color get slate => _of(Shade.slate);
  Color get faint => _of(Shade.faint);
  Color get accent => _of(Shade.accent);
  Color get accentInk => _of(Shade.accentInk);
  Color get edge => _of(Shade.edge);
  Color get blue => _of(Shade.blue);
  Color get blueSoft => _of(Shade.blueSoft);
  Color get bar => _of(Shade.bar);
  Color get barLow => _of(Shade.barLow);
  Color get track => _of(Shade.track);
  Color get warm => _of(Shade.warm);
  Color get warmInk => _of(Shade.warmInk);
  Color get menu => _of(Shade.menu);
  Color get menuOn => _of(Shade.menuOn);
  Color get menuInk => _of(Shade.menuInk);
  Color get menuSoft => _of(Shade.menuSoft);
  Color get menuIcon => _of(Shade.menuIcon);
  Color get mark => _of(Shade.mark);
  Color get markInk => _of(Shade.markInk);
  Color get sky => _of(Shade.sky);
  Color get skyLow => _of(Shade.skyLow);
  Color get dusk => _of(Shade.dusk);
  Color get hill => _of(Shade.hill);
  Color get hillFar => _of(Shade.hillFar);
  Color get sun => _of(Shade.sun);
  Color get glow => _of(Shade.glow);
  Color get moon => _of(Shade.moon);
  Color get star => _of(Shade.star);
  Color get cloud => _of(Shade.cloud);
  Color get cloudFar => _of(Shade.cloudFar);
  Color get hawk => _of(Shade.hawk);
  Color get hawkBar => _of(Shade.hawkBar);

  /// The colour of a mood and the paler one behind it.
  (Color, Color) of(Tone tone) => switch (tone) {
    Tone.eye => (_of(Shade.eye), _of(Shade.eyeSoft)),
    Tone.ok => (_of(Shade.ok), _of(Shade.okSoft)),
    Tone.no => (_of(Shade.no), _of(Shade.noSoft)),
    Tone.blue => (blue, blueSoft),
    Tone.warm => (warmInk, warm),
    Tone.quiet => (slate, sunk),
  };

  /// Behind a number that is waiting for you: the most urgent one is as bright as a button.
  (Color, Color) count(bool first) => first ? (accentInk, accent) : (edge, warm);

  @override
  Tones copyWith() => this;
  @override
  Tones lerp(Tones? other, double t) => t < .5 || other == null ? this : other;
}

enum Tone { quiet, eye, ok, no, blue, warm }

extension Look on BuildContext {
  Tones get tones => Theme.of(this).extension<Tones>()!;
  TextStyle get title => TextStyle(fontSize: 22, height: 1.2, fontWeight: FontWeight.w700, letterSpacing: -.3, color: tones.ink);
  TextStyle get head => TextStyle(fontSize: 17, height: 1.3, fontWeight: FontWeight.w700, letterSpacing: -.1, color: tones.ink);
  TextStyle get strong => TextStyle(fontSize: 15, height: 1.35, fontWeight: FontWeight.w600, color: tones.ink);
  TextStyle get plain => TextStyle(fontSize: 15, height: 1.45, color: tones.ink);
  TextStyle get soft => TextStyle(fontSize: 14, height: 1.4, color: tones.slate);
  TextStyle get small => TextStyle(fontSize: 13, height: 1.4, color: tones.slate);
}

const numbers = [FontFeature.tabularFigures()];

ThemeData theme(Brightness brightness) {
  final t = brightness == Brightness.dark ? Tones.dark : Tones.light;
  final scheme = ColorScheme(
    brightness: brightness, primary: t.blue, onPrimary: t.card, primaryContainer: t.blueSoft, onPrimaryContainer: t.ink, secondary: t.slate, onSecondary: t.card, secondaryContainer: t.sunk, onSecondaryContainer: t.ink,
    error: t.of(Tone.no).$1, onError: t.card, errorContainer: t.of(Tone.no).$2, onErrorContainer: t.ink, surface: t.paper, onSurface: t.ink, onSurfaceVariant: t.slate, surfaceContainerLowest: t.card, surfaceContainerLow: t.card, surfaceContainer: t.card, surfaceContainerHigh: t.card, surfaceContainerHighest: t.sunk,
    outline: t.faint, outlineVariant: t.line, inverseSurface: t.ink, onInverseSurface: t.paper, inversePrimary: t.mark,
  ); // dart format: keep the pairs together
  final round = RoundedRectangleBorder(borderRadius: BorderRadius.circular(10));
  const label = TextStyle(fontSize: 14.5, fontWeight: FontWeight.w600);
  const inside = EdgeInsets.symmetric(horizontal: 16, vertical: 10);
  OutlineInputBorder edge(Color c, [double w = 1]) => OutlineInputBorder(borderRadius: BorderRadius.circular(10), borderSide: BorderSide(color: c, width: w));
  return ThemeData(
    colorScheme: scheme, scaffoldBackgroundColor: t.paper, extensions: [t], splashFactory: InkSparkle.splashFactory,
    appBarTheme: AppBarTheme(backgroundColor: t.paper, foregroundColor: t.ink, elevation: 0, scrolledUnderElevation: 0, centerTitle: false, actionsIconTheme: IconThemeData(color: t.edge), titleTextStyle: TextStyle(fontSize: 19, fontWeight: FontWeight.w700, letterSpacing: -.2, color: t.ink)),
    navigationBarTheme: NavigationBarThemeData(backgroundColor: t.menu, indicatorColor: t.menuOn, height: 66, elevation: 0, iconTheme: WidgetStateProperty.resolveWith((s) => IconThemeData(size: 23, color: s.contains(WidgetState.selected) ? t.menuInk : t.menuIcon)),
        labelTextStyle: WidgetStateProperty.resolveWith((s) => TextStyle(fontSize: 12, fontWeight: s.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500, color: s.contains(WidgetState.selected) ? Colors.white : t.menuSoft))),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(backgroundColor: t.accent, foregroundColor: t.accentInk, shape: round, padding: inside, minimumSize: const Size(44, 44), textStyle: label)),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(shape: round, padding: inside, minimumSize: const Size(44, 44), textStyle: label, foregroundColor: t.ink, iconColor: t.edge, backgroundColor: t.card, side: BorderSide(color: t.line))),
    textButtonTheme: TextButtonThemeData(style: TextButton.styleFrom(shape: round, padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 10), minimumSize: const Size(44, 44), textStyle: label, foregroundColor: t.blue)),
    inputDecorationTheme: InputDecorationTheme(filled: true, fillColor: t.card, isDense: true, contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12), hintStyle: TextStyle(color: t.faint), border: edge(t.line), enabledBorder: edge(t.line), focusedBorder: edge(t.blue, 1.6)),
    dividerTheme: DividerThemeData(color: t.line, space: 1, thickness: 1), progressIndicatorTheme: ProgressIndicatorThemeData(color: t.edge, linearTrackColor: t.line, circularTrackColor: Colors.transparent),
    snackBarTheme: SnackBarThemeData(behavior: SnackBarBehavior.floating, backgroundColor: t.ink, contentTextStyle: TextStyle(color: t.paper, fontSize: 14.5), shape: round),
    bottomSheetTheme: BottomSheetThemeData(backgroundColor: t.card, showDragHandle: true, dragHandleColor: t.line), dialogTheme: DialogThemeData(backgroundColor: t.card, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)), titleTextStyle: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: t.ink)),
    tabBarTheme: TabBarThemeData(labelColor: t.of(Tone.eye).$1, unselectedLabelColor: t.slate, indicatorColor: t.edge, dividerColor: t.line, labelStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w700), unselectedLabelStyle: const TextStyle(fontSize: 14.5, fontWeight: FontWeight.w500)),
    checkboxTheme: CheckboxThemeData(fillColor: WidgetStateProperty.resolveWith((s) => s.contains(WidgetState.selected) ? t.accent : null), checkColor: WidgetStatePropertyAll(t.accentInk), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(4)), side: BorderSide(color: t.faint, width: 1.6)),
  );
}
