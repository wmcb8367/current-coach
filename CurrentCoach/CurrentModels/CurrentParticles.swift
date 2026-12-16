import Foundation

/// The moving streaks that show which way the water goes and how fast:
/// each one is dropped on the water at random, carried by the current for
/// a few seconds, and leaves a short tail that fades away behind it, the way
/// windy.com draws wind. Positions are in grid coordinates (columns from the
/// west edge, rows from the south edge).
///
/// The tail covers a fixed time, `trailSeconds`, not a fixed number of
/// frames, so it is as long on a 120 Hz screen as on a 30 Hz one, and its
/// length on screen is the distance the water covers in that time: short in
/// a weak stream, longer in a strong one.
///
/// Given the coastline, no streak goes ashore: one that meets the land
/// runs along the shore, and one with nowhere to go fades out where it is.
struct CurrentParticleSystem: Sendable {
    struct Point: Sendable, Equatable {
        var x: Double
        var y: Double
        /// The streak's age, in seconds, when it was here.
        var t: Double = 0
    }

    struct Particle: Sendable, Equatable {
        var trail: [Point]
        var age: Double
        var life: Double

        /// 0 when just dropped or about to go, 1 in the middle of its life.
        var strength: Double {
            guard life > 0 else { return 0 }
            let share = age / life
            return max(0, min(1, min(share / 0.15, (1 - share) / 0.3)))
        }

        /// How bright the tail is at `point`: full at the head, falling to
        /// nothing at its far end, times `strength`.
        func brightness(at point: Point) -> Double {
            guard let head = trail.last else { return 0 }
            let share = 1 - (head.t - point.t) / CurrentParticleSystem.trailSeconds
            return strength * max(0, min(1, share))
        }
    }

    /// The part of the grid the streaks live in, usually what is on screen.
    struct Bounds: Sendable, Equatable {
        var minX: Double
        var maxX: Double
        var minY: Double
        var maxY: Double

        var isEmpty: Bool { !(maxX > minX && maxY > minY) }
    }

    /// How far back in time a tail reaches.
    static let trailSeconds = 0.4
    /// How often a tail keeps a point. Between two kept points the head
    /// moves on every frame, so the motion is as smooth as the screen.
    static let sampleSeconds = 1.0 / 30.0

    private(set) var particles: [Particle]
    private var random: SplitMix64

    init(count: Int, seed: UInt64 = 0x5EED) {
        random = SplitMix64(state: seed)
        particles = Array(repeating: Particle(trail: [], age: 0, life: 0), count: max(0, count))
    }

    mutating func resize(to count: Int) {
        let count = max(0, count)
        if count < particles.count {
            particles.removeLast(particles.count - count)
        } else if count > particles.count {
            particles.append(contentsOf: Array(repeating: Particle(trail: [], age: 0, life: 0), count: count - particles.count))
        }
    }

    /// Forget every streak, for when the map jumps somewhere else.
    mutating func reset() {
        for index in particles.indices {
            particles[index] = Particle(trail: [], age: 0, life: 0)
        }
    }

    /// Move every streak on by `dt` seconds of screen time. `cellsPerSecond`
    /// is how many grid cells a current of one metre per second covers in
    /// one second of screen time, across and up. `coast` is the venue's
    /// coastline, if it has one that belongs to this map.
    mutating func step(
        frame: CurrentFrame,
        bounds: Bounds,
        dt: Double,
        cellsPerSecond: (x: Double, y: Double),
        coast: CurrentWaterMask? = nil
    ) {
        guard !bounds.isEmpty, dt > 0 else { return }
        let coast = coast.flatMap { $0.fits(rows: frame.rows, cols: frame.cols) ? $0 : nil }
        for index in particles.indices {
            var particle = particles[index]
            var alive = particle.age < particle.life
            if alive, let head = particle.trail.last, let velocity = frame.velocity(x: head.x, y: head.y) {
                let wanted = Point(
                    x: head.x + velocity.u * cellsPerSecond.x * dt,
                    y: head.y + velocity.v * cellsPerSecond.y * dt
                )
                var next: Point
                if let free = Self.held(from: head, to: wanted, coast: coast, side: index % 2 == 0 ? -1 : 1) {
                    next = free
                } else {
                    // Nowhere to go but ashore: stay here and fade out.
                    next = head
                    particle.life = min(particle.life, particle.age / 0.7)
                }
                if next.x < bounds.minX || next.x > bounds.maxX || next.y < bounds.minY || next.y > bounds.maxY {
                    alive = false
                } else {
                    particle.age += dt
                    next.t = particle.age
                    Self.extend(&particle.trail, to: next)
                }
            } else {
                alive = false
            }
            if !alive {
                particle = drop(frame: frame, bounds: bounds, coast: coast)
            }
            particles[index] = particle
        }
    }

    /// Moves the head of a tail to `head`, keeping a point behind it every
    /// `sampleSeconds`, and cuts the tail to `trailSeconds`. The far end is
    /// cut partway along its last piece, so the tail shortens smoothly
    /// rather than a piece at a time.
    static func extend(_ trail: inout [Point], to head: Point) {
        let count = trail.count
        if count >= 2, head.t - trail[count - 2].t < sampleSeconds {
            trail[count - 1] = head
        } else {
            trail.append(head)
        }
        let cutoff = head.t - trailSeconds
        var drop = 0
        while trail.count - drop > 2, trail[drop + 1].t <= cutoff { drop += 1 }
        if drop > 0 { trail.removeFirst(drop) }
        if trail.count >= 2, trail[0].t < cutoff {
            let a = trail[0]
            let b = trail[1]
            let share = b.t > a.t ? (cutoff - a.t) / (b.t - a.t) : 1
            trail[0] = Point(x: a.x + share * (b.x - a.x), y: a.y + share * (b.y - a.y), t: cutoff)
        }
    }

    /// Where a streak that sets out from `head` for `wanted` ends up.
    /// There, if that is on the water. If the shore is in the way it runs
    /// along it: the step is turned 30 and then 60 degrees to either side
    /// (`side`, 1 or -1, says which is tried first) and shortened to the
    /// part of it that points that way. Nil if every way is ashore.
    static func held(from head: Point, to wanted: Point, coast: CurrentWaterMask?, side: Double = 1) -> Point? {
        guard let coast, !coast.isWater(x: wanted.x, y: wanted.y) else { return wanted }
        let dx = wanted.x - head.x
        let dy = wanted.y - head.y
        // The cosine squared, and the cosine times the sine, of 30 and 60 degrees.
        for along in [0.75, 0.25] {
            for across in [0.4330127 * side, -0.4330127 * side] {
                let turned = Point(x: head.x + along * dx - across * dy, y: head.y + across * dx + along * dy)
                if coast.isWater(x: turned.x, y: turned.y) { return turned }
            }
        }
        return nil
    }

    /// A new streak somewhere on the water inside the bounds. If a few tries
    /// all land ashore it waits, out of sight, for the next step.
    private mutating func drop(frame: CurrentFrame, bounds: Bounds, coast: CurrentWaterMask?) -> Particle {
        for _ in 0..<6 {
            let point = Point(
                x: bounds.minX + random.unit() * (bounds.maxX - bounds.minX),
                y: bounds.minY + random.unit() * (bounds.maxY - bounds.minY)
            )
            if coast?.isWater(x: point.x, y: point.y) ?? true, frame.velocity(x: point.x, y: point.y) != nil {
                return Particle(trail: [point], age: 0, life: 2.5 + 3.5 * random.unit())
            }
        }
        return Particle(trail: [], age: 0, life: 0)
    }
}

/// A small, repeatable random number generator.
struct SplitMix64: Sendable {
    var state: UInt64

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }

    /// A number from 0 up to, not including, 1.
    mutating func unit() -> Double {
        Double(next() >> 11) / Double(1 << 53)
    }
}
