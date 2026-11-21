import 'dart:ui' as ui;

import 'package:flutter/material.dart';

import '../models/report_data.dart';

/// Colours shared with the web app (light only, flat, WCAG AA on white).
class Hp {
  static const ink = Color(0xFF0F172A);
  static const ink2 = Color(0xFF334155);
  static const muted = Color(0xFF475569);
  static const line = Color(0xFFE2E8F0);
  static const soft = Color(0xFFF4F7F3);
  static const green = Color(0xFF15803D);
  static const greenSoft = Color(0xFFDCFCE7);
  static const blue = Color(0xFF1D4ED8);
  static const blueSoft = Color(0xFFDBEAFE);
  static const teal = Color(0xFF0F766E);
  static const tealSoft = Color(0xFFCCFBF1);
  static const orange = Color(0xFFC2410C);
  static const orangeSoft = Color(0xFFFFEDD5);
  static const amber = Color(0xFFB45309);
  static const red = Color(0xFFB91C1C);
  static const yellow = Color(0xFFFDE047);
}

/// Round icon holder (icons always sit in circles).
class RoundIcon extends StatelessWidget {
  final IconData icon;
  final Color fg;
  final Color bg;
  final double size;
  const RoundIcon(this.icon, {super.key, required this.fg, required this.bg, this.size = 40});

  @override
  Widget build(BuildContext context) => Container(
        width: size,
        height: size,
        decoration: BoxDecoration(color: bg, shape: BoxShape.circle),
        child: Icon(icon, color: fg, size: size * 0.52),
      );
}

/// Crop → simple outlined icon and group colours (same groups as the web dropdown).
({IconData icon, Color fg, Color bg}) cropStyle(String id) {
  switch (id) {
    case 'zboza_ozime':
    case 'zboza_jare':
      return (icon: Icons.grass, fg: const Color(0xFF92400E), bg: const Color(0xFFFEF3C7));
    case 'kukurydza_ziarno':
    case 'kukurydza_kiszonka':
      return (icon: Icons.grain, fg: const Color(0xFF92400E), bg: const Color(0xFFFEF3C7));
    case 'ziemniak_wczesny':
    case 'ziemniak':
    case 'burak':
      return (icon: Icons.spa_outlined, fg: const Color(0xFF9A3412), bg: const Color(0xFFFFEDD5));
    case 'rzepak':
      return (icon: Icons.local_florist_outlined, fg: const Color(0xFF3F6212), bg: const Color(0xFFECFCCB));
    case 'straczkowe':
      return (icon: Icons.eco_outlined, fg: const Color(0xFF3F6212), bg: const Color(0xFFECFCCB));
    case 'warzywa':
    case 'truskawki':
      return (icon: Icons.eco_outlined, fg: Hp.green, bg: Hp.greenSoft);
    case 'drzewa_owocowe':
    case 'krzewy_owocowe':
      return (icon: Icons.park_outlined, fg: Hp.red, bg: const Color(0xFFFEE2E2));
    default:
      return (icon: Icons.eco_outlined, fg: const Color(0xFF6D28D9), bg: const Color(0xFFEDE9FE));
  }
}

/// Frosted light card placed over the photo.
class Glass extends StatelessWidget {
  final Widget child;
  final double radius;
  final EdgeInsets padding;
  const Glass({super.key, required this.child, this.radius = 28, this.padding = const EdgeInsets.all(14)});

  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(radius),
        child: BackdropFilter(
          filter: ui.ImageFilter.blur(sigmaX: 16, sigmaY: 16),
          child: Container(
            padding: padding,
            decoration: BoxDecoration(
              color: Colors.white.withValues(alpha: 0.84),
              borderRadius: BorderRadius.circular(radius),
              border: Border.all(color: Colors.white.withValues(alpha: 0.7)),
            ),
            child: child,
          ),
        ),
      );
}

/// Weather card in the style of the inspiration: big temperature, illustration and plain line icons.
/// Only values present in the report are shown; the picture follows the rain forecast only.
class WeatherGlassCard extends StatelessWidget {
  final ReportData r;
  const WeatherGlassCard({super.key, required this.r});

  static String _d1(double v) => v.toStringAsFixed(1).replaceAll('.', ',');

  @override
  Widget build(BuildContext context) {
    final items = <(IconData, String, String)>[
      if (r.windMs != null) (Icons.air, '${_d1(r.windMs!)} m/s', 'Wiatr'),
      if (r.waterPct != null) (Icons.water_drop_outlined, '${r.waterPct!.round()}%', 'Wilgotność gleby'),
      if (r.rainNext3Mm != null) (Icons.cloud_outlined, '${r.rainNext3Mm!.round()} mm', 'Deszcz 3 dni'),
    ];
    final rainy = (r.rainNext3Mm ?? 0) >= 1;
    final src = r.synopStation != null ? 'IMGW ${r.synopStation}' : 'prognoza i bilans wody';
    return Glass(
      padding: const EdgeInsets.all(18),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, mainAxisSize: MainAxisSize.min, children: [
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('Pogoda dziś', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: Hp.ink2)),
              const SizedBox(height: 4),
              r.airTempC != null
                  ? Text('${r.airTempC!.round()}°',
                      style: const TextStyle(fontSize: 60, height: 1, fontWeight: FontWeight.w700, color: Hp.ink, letterSpacing: -2))
                  : Text(rainy ? 'Deszcz w prognozie' : 'Bez deszczu w 3 dni',
                      style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700, color: Hp.ink)),
              const SizedBox(height: 4),
              Text(src, style: const TextStyle(fontSize: 12, color: Hp.muted)),
            ]),
          ),
          _WeatherArt(rainy: rainy),
        ]),
        if (items.isNotEmpty) ...[
          const SizedBox(height: 14),
          LayoutBuilder(builder: (context, c) {
            final w = (c.maxWidth - 16) / 3;
            return Wrap(
              spacing: 8,
              runSpacing: 14,
              children: [
                for (final it in items)
                  SizedBox(
                    width: w,
                    child: Column(children: [
                      Icon(it.$1, size: 22, color: Hp.ink2),
                      const SizedBox(height: 4),
                      Text(it.$2, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: Hp.ink)),
                      Text(it.$3, textAlign: TextAlign.center, style: const TextStyle(fontSize: 11.5, color: Hp.muted)),
                    ]),
                  ),
              ],
            );
          }),
        ],
      ]),
    );
  }
}

/// Sun behind a cloud, with rain drops when rain is forecast.
class _WeatherArt extends StatelessWidget {
  final bool rainy;
  const _WeatherArt({required this.rainy});

  @override
  Widget build(BuildContext context) => SizedBox(
        width: 104,
        height: 84,
        child: Stack(children: [
          const Positioned(left: 8, top: 0, child: Icon(Icons.circle, size: 52, color: Color(0xFFFACC15))),
          const Positioned(left: 22, top: 14, child: Icon(Icons.cloud, size: 78, color: Color(0xFFF1F5F9))),
          if (rainy)
            const Positioned(
              left: 40,
              top: 64,
              child: Row(children: [
                Icon(Icons.water_drop, size: 14, color: Hp.blue),
                SizedBox(width: 6),
                Icon(Icons.water_drop, size: 14, color: Hp.blue),
                SizedBox(width: 6),
                Icon(Icons.water_drop, size: 14, color: Hp.blue),
              ]),
            ),
        ]),
      );
}

/// Coloured decision card (flat).
class DecisionCard extends StatelessWidget {
  final ReportData r;
  const DecisionCard({super.key, required this.r});

  @override
  Widget build(BuildContext context) {
    final (Color bg, IconData icon) = switch (r.decision) {
      'now' => (Hp.blue, Icons.water_drop_outlined),
      'later' => (Hp.amber, Icons.schedule),
      'off' => (const Color(0xFF475569), Icons.pause_circle_outline),
      _ => (Hp.green, Icons.check_rounded),
    };
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(24)),
      child: Row(children: [
        RoundIcon(icon, fg: Colors.white, bg: Colors.white.withValues(alpha: 0.2), size: 48),
        const SizedBox(width: 14),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(r.headline, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w800, color: Colors.white)),
            if (r.reason.isNotEmpty) ...[
              const SizedBox(height: 2),
              Text(r.reason, style: const TextStyle(fontSize: 13.5, color: Colors.white)),
            ],
          ]),
        ),
      ]),
    );
  }
}
