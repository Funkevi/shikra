import 'dart:math';

import 'package:flutter/material.dart';

import 'theme.dart';

/// A greeting with a shikra over orange hills: under the sun in light colours, under moon and stars in dark ones. The web app draws the same, in web/js/today.js.
class Sky extends StatelessWidget {
  const Sky({super.key, required this.child});
  final Widget child;
  @override
  Widget build(BuildContext context) => ClipRRect(
    borderRadius: BorderRadius.circular(18),
    child: CustomPaint(
      painter: _Scene(context.tones),
      child: ConstrainedBox(constraints: const BoxConstraints(minHeight: 128, minWidth: double.infinity), child: Padding(padding: const EdgeInsets.all(18), child: child)),
    ),
  );
}

class _Scene extends CustomPainter {
  _Scene(this.t);
  final Tones t;

  static final _wings = _path(
    'M -5 -8 C -13 -13 -28 -18 -45 -16 C -57 -14.5 -66 -8 -72 0 C -64 -4 -58 -4 -53 -2 C -57 1 -59 4 -60 8 C -53 3 -47 2 -42 4 C -44 7 -45 10 -45 14 C -36 7 -22 8 -9 14 C -8 22 -8 30 -11 42 L 0 37 L 11 42 '
    'C 8 30 8 22 9 14 C 22 8 36 7 45 14 C 45 10 44 7 42 4 C 47 2 53 3 60 8 C 59 4 57 1 53 -2 C 58 -4 64 -4 72 0 C 66 -8 57 -14.5 45 -16 C 28 -18 13 -13 5 -8 Z',
  );
  static final _moon = Path.combine(PathOperation.difference, _round(468, 58, 33), _round(483, 47, 28));
  static final _rear = _path('M 0 160 C 80 157 130 124 214 121 C 298 118 352 146 430 128 C 508 110 530 106 560 105 L 560 160 Z');
  static final _near = _path('M 96 160 C 190 155 246 134 322 134 C 398 134 436 153 500 145 C 526 141 546 135 560 131 L 560 160 Z');
  static const _stars = <(double, double, double)>[(96, 30, 2.6), (168, 74, 1.7), (226, 22, 1.9), (118, 112, 2.2), (404, 24, 3), (546, 74, 2.4), (540, 28, 1.8), (40, 92, 1.8)];

  static Path _round(double x, double y, double r) => Path()..addOval(Rect.fromCircle(center: Offset(x, y), radius: r));

  /// Reads a path as SVG writes it, with a space between everything and only the four letters M, C, L and Z.
  static Path _path(String text) {
    final path = Path(), parts = text.split(' ');
    for (var i = 0; i < parts.length;) {
      final letter = parts[i++];
      final n = [for (; i < parts.length && double.tryParse(parts[i]) != null; i++) double.parse(parts[i])];
      switch (letter) {
        case 'M':
          path.moveTo(n[0], n[1]);
        case 'C':
          path.cubicTo(n[0], n[1], n[2], n[3], n[4], n[5]);
        case 'L':
          path.lineTo(n[0], n[1]);
        case 'Z':
          path.close();
      }
    }
    return path;
  }

  /// The scene is 560 wide and 160 high, and keeps to the right. On a narrow screen the bird flies lower, clear of the words.
  @override
  void paint(Canvas canvas, Size size) {
    final all = Offset.zero & size, narrow = size.width < 600, k = (size.height + (narrow ? 14 : 0)) / 160;
    canvas.drawRect(all, Paint()..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [t.sky, t.skyLow, t.dusk], stops: const [0, .55, 1]).createShader(all));
    Paint fill(Color c) => Paint()..color = c;
    canvas.save();
    canvas.translate(size.width - 560 * k + (narrow ? 36 : 0), narrow ? -14 : 0);
    canvas.scale(k);
    for (final (x, y, r) in _stars) {
      if (narrow && x < 300) continue;
      canvas.drawPath(Path()..addPolygon([for (var i = 0; i < 8; i++) Offset(x + (i.isEven ? 2 * r : .707 * r) * sin(i * pi / 4), y - (i.isEven ? 2 * r : .707 * r) * cos(i * pi / 4))], true), fill(t.star));
    }
    canvas.drawPath(_round(468, 58, 48), fill(t.glow.withValues(alpha: .7)));
    canvas.drawPath(_round(468, 58, 33), fill(t.sun));
    canvas.drawPath(_moon, fill(t.moon));
    for (final (color, x, y, s) in [(t.cloudFar, 500.0, 100.0, .8), (t.cloudFar, 190.0, 112.0, .7), (t.cloud, 366.0, 84.0, 1.0)]) {
      canvas.save();
      canvas.translate(x, y);
      canvas.scale(s);
      for (final (cx, cy, r) in const [(17.0, 31.0, 17.0), (42.0, 20.0, 27.0), (70.0, 28.0, 20.0), (90.0, 34.0, 14.0)]) {
        canvas.drawCircle(Offset(cx, cy), r, fill(color));
      }
      canvas.drawRect(const Rect.fromLTWH(0, 31, 104, 60), fill(color));
      canvas.restore();
    }
    canvas.drawPath(_rear, fill(t.hillFar));
    canvas.drawPath(_near, fill(t.hill));
    canvas.translate(312, 66);
    canvas.rotate(-14 * pi / 180);
    if (narrow) {
      canvas.translate(98, 78);
      canvas.scale(.68);
    }
    canvas.drawPath(_wings, fill(t.hawk));
    final bar = Paint()..color = t.hawkBar..strokeWidth = 2.4;
    canvas.drawLine(const Offset(-7, 23.5), const Offset(7, 23.5), bar);
    canvas.drawLine(const Offset(-8, 30), const Offset(8, 30), bar);
    canvas.drawPath(_path('M -3.2 -17 L 0 -24.5 L 3.2 -17 Z'), fill(t.mark));
    canvas.drawOval(Rect.fromCenter(center: const Offset(0, -10.5), width: 14, height: 17), fill(Colors.white));
    canvas.restore();
  }

  @override
  bool shouldRepaint(_Scene old) => old.t != t;
}
