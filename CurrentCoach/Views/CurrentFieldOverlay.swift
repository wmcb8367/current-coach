import SwiftUI

/// Keeps the moving streaks between frames of the animation. The drawing
/// code asks it for the streaks at each tick; a lock keeps that safe from
/// wherever the canvas is drawn.
final class CurrentParticleEngine: @unchecked Sendable {
    private let lock = NSLock()
    private var system = CurrentParticleSystem(count: 0)
    private var lastTick: Date?

    func advance(
        to now: Date,
        frame: CurrentFrame,
        bounds: CurrentParticleSystem.Bounds,
        count: Int,
        cellsPerSecond: (x: Double, y: Double),
        coast: CurrentWaterMask? = nil
    ) -> [CurrentParticleSystem.Particle] {
        lock.lock()
        defer { lock.unlock() }
        if system.particles.count != count { system.resize(to: count) }
        // After a pause (the tab was away, or a frame was missed) carry on
        // smoothly rather than jumping.
        let elapsed = lastTick.map { now.timeIntervalSince($0) } ?? 0
        lastTick = now
        if elapsed > 0 {
            system.step(frame: frame, bounds: bounds, dt: min(elapsed, 0.05), cellsPerSecond: cellsPerSecond, coast: coast)
        }
        return system.particles
    }

    func reset() {
        lock.lock()
        defer { lock.unlock() }
        system.reset()
        lastTick = nil
    }
}

extension CurrentRaster {
    /// The picture as an image the canvas can draw.
    var cgImage: CGImage? {
        guard let provider = CGDataProvider(data: Data(pixels) as CFData) else { return nil }
        return CGImage(
            width: width,
            height: height,
            bitsPerComponent: 8,
            bitsPerPixel: 32,
            bytesPerRow: width * 4,
            space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
            provider: provider,
            decode: nil,
            shouldInterpolate: true,
            intent: .defaultIntent
        )
    }
}

/// The current drawn over the map: the speed as colour, and streaks that
/// drift with the water. It sits on top of the map and lets every touch
/// through to it.
struct CurrentFieldOverlay: View {
    /// The current the streaks follow.
    let frame: CurrentFrame?
    /// The venue's coastline, which no streak crosses.
    var coast: CurrentWaterMask?
    let image: CGImage?
    let grid: CurrentMapGrid?
    /// Where the grid's edges are on screen: left is west, top is north.
    let box: CGRect?
    let showStreaks: Bool
    let engine: CurrentParticleEngine

    /// How many steps of brightness a tail is drawn in, from faint to full.
    private static let shades = 12

    var body: some View {
        ZStack {
            // The colour changes only when the map moves or the hour does,
            // so it is drawn apart from the streaks, not again every frame.
            Canvas { context, _ in
                drawColour(in: &context)
            }
            // The streaks move on every frame the screen shows (60 or more a
            // second), each by the time that has really passed since the last.
            TimelineView(.animation(paused: frame == nil || !showStreaks)) { timeline in
                Canvas { context, size in
                    drawStreaks(in: &context, size: size, now: timeline.date)
                }
            }
        }
        .allowsHitTesting(false)
    }

    private func drawColour(in context: inout GraphicsContext) {
        guard let box, box.width > 2, box.height > 2, let image, image.width > 1, image.height > 1 else { return }
        // Pixel centres sit on the grid's edges, so the picture overhangs by half a pixel.
        let halfX = box.width / CGFloat(image.width - 1) / 2
        let halfY = box.height / CGFloat(image.height - 1) / 2
        context.draw(
            Image(decorative: image, scale: 1).interpolation(.medium),
            in: box.insetBy(dx: -halfX, dy: -halfY)
        )
    }

    private func drawStreaks(in context: inout GraphicsContext, size: CGSize, now: Date) {
        guard showStreaks, let frame, let box, let grid, box.width > 2, box.height > 2 else { return }
        let visible = box.intersection(CGRect(origin: .zero, size: size))
        guard !visible.isNull, visible.width > 2, visible.height > 2 else { return }

        let cols = Double(grid.cols - 1)
        let rows = Double(grid.rows - 1)
        let bounds = CurrentParticleSystem.Bounds(
            minX: Double((visible.minX - box.minX) / box.width) * cols,
            maxX: Double((visible.maxX - box.minX) / box.width) * cols,
            minY: Double((box.maxY - visible.maxY) / box.height) * rows,
            maxY: Double((box.maxY - visible.minY) / box.height) * rows
        )
        // Half a knot crosses a thirtieth of the visible water each second,
        // whatever the zoom: the speed reads from how fast a streak moves,
        // and with tails of 0.4 seconds even a strong stream draws short ones.
        let metres = grid.metresPerCell
        let visibleMetres = (bounds.maxY - bounds.minY) * metres.y
        let timeScale = (1.0 / 30.0) * visibleMetres / (0.5 / CurrentVector.knotsPerMetrePerSecond)
        // Short tails need more of them to fill the water.
        let count = min(1500, max(150, Int(visible.width * visible.height / 400)))
        let particles = engine.advance(
            to: now,
            frame: frame,
            bounds: bounds,
            count: count,
            cellsPerSecond: (x: timeScale / metres.x, y: timeScale / metres.y),
            coast: coast
        )

        // Each piece of a tail goes in the path of its brightness: bright at
        // the head, fading to nothing at the far end, as on windy.com.
        let shades = Self.shades
        var paths = [Path](repeating: Path(), count: shades)
        func place(_ point: CurrentParticleSystem.Point) -> CGPoint {
            CGPoint(
                x: box.minX + CGFloat(point.x / cols) * box.width,
                y: box.maxY - CGFloat(point.y / rows) * box.height
            )
        }
        for particle in particles where particle.trail.count > 1 {
            var from = place(particle.trail[0])
            for point in particle.trail.dropFirst() {
                let to = place(point)
                let shade = min(shades - 1, Int(particle.brightness(at: point) * Double(shades)))
                if shade > 0 {
                    paths[shade].move(to: from)
                    paths[shade].addLine(to: to)
                }
                from = to
            }
        }
        let style = StrokeStyle(lineWidth: 1.6, lineCap: .butt, lineJoin: .round)
        for (shade, path) in paths.enumerated() where shade > 0 {
            context.stroke(path, with: .color(.white.opacity(0.9 * (Double(shade) + 0.5) / Double(shades))), style: style)
        }
    }
}

/// The colour key: slack water on the left, a strong stream on the right.
/// The steps of the scale are spaced evenly, so the weak end, where most
/// sailing happens, gets as much room as the strong end.
struct CurrentLegendView: View {
    var scale: CurrentColorScale = .standard
    private let marks: [Double] = [0, 0.3, 0.5, 1, 2, 4]

    /// Where a speed sits along the key, 0 to 1.
    private func position(_ knots: Double) -> CGFloat {
        let stops = scale.stops
        guard stops.count > 1 else { return 0 }
        guard let upper = stops.firstIndex(where: { $0.knots >= knots }) else { return 1 }
        if upper == 0 { return 0 }
        let a = stops[upper - 1]
        let b = stops[upper]
        let share = (knots - a.knots) / (b.knots - a.knots)
        return CGFloat((Double(upper - 1) + share) / Double(stops.count - 1))
    }

    private var gradient: LinearGradient {
        let count = max(scale.stops.count - 1, 1)
        let stops = scale.stops.enumerated().map { index, stop in
            Gradient.Stop(
                color: Color(red: stop.red, green: stop.green, blue: stop.blue),
                location: CGFloat(index) / CGFloat(count)
            )
        }
        return LinearGradient(stops: stops, startPoint: .leading, endPoint: .trailing)
    }

    private func text(_ mark: Double) -> String {
        if mark == 0 { return "0" }
        return mark < 1 ? String(format: ".%.0f", mark * 10) : String(format: "%.0f", mark)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            GeometryReader { geometry in
                ZStack(alignment: .topLeading) {
                    Capsule().fill(gradient).frame(height: 8)
                    ForEach(marks, id: \.self) { mark in
                        Text(text(mark))
                            .font(.system(size: 10, weight: .semibold))
                            .foregroundStyle(NT.textSecondary)
                            .fixedSize()
                            .position(
                                x: min(geometry.size.width - 4, max(4, geometry.size.width * position(mark))),
                                y: 17
                            )
                    }
                }
            }
            .frame(height: 24)
            Text("knots")
                .font(.system(size: 9, weight: .semibold))
                .foregroundStyle(NT.textDim)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
        .frame(width: 170)
        .background(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .fill(NT.bgPrimary.opacity(0.82))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .strokeBorder(NT.borderSubtle, lineWidth: 1)
        )
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Colour key: dark blue is slack water, yellow one knot, red two knots and more")
    }
}
