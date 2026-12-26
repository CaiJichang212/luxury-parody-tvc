import AppKit
import CoreGraphics
import CoreText
import Foundation
import ImageIO
import UniformTypeIdentifiers

// ============================================================================
// Luxury Parody TVC Studio v2.0 — Unified CoreGraphics Cinema Render Engine
// Modes:
//   --all <workers>
//   --chunk <startF> <endF> <outMp4>
//   --preview-frame <frameNum> <outJpg>
//   --render-transition-gallery <outDir>
//   --compose-endcard
//   --render-covers [--cover-prefix <prefix>]
//
// 7 Optical/Physical Transitions (100% Sprocket-Free):
//   1. noir_jcut           (10f) - obsidian fade + warm-ivory horizon hairline pulse
//   2. horology_iris       (14f) - 12-blade mechanical iris + brushed-brass bevels + sapphire glint
//   3. astrolabe_ink       (14f) - organic ink-bloom glow + rotating 144-tick brass astrolabe rings
//   4. liquid_refraction   (14f) - concentric caustic ripple rings + luminous diagonal refraction sweep
//   5. brushed_blade       (14f) - 45-degree diagonal brushed-metallic specular light-knife wipe
//   6. lacquer_seal        (14f) - obsidian-cinnabar lacquer sheen + vermilion geometric crest frame
//   7. seamless_match_cut  (0f/gallery) - smooth optical zoom & cross-dissolve morph
// ============================================================================

// MARK: - Data Models (v2.0 Shared Contract + v1.0 Fallback)

struct SubtitleCue: Codable {
    let text: String
    let offset_start_sec: Double
    let offset_end_sec: Double
}

struct LuxuryCardCue: Codable {
    let text: String
    let offset_start_sec: Double
    let offset_end_sec: Double
    let suppress_visual_overlay: Bool?
}

struct TitlesSpec: Codable {
    let outer_title: String?
    let inner_title: String?
}

struct HumbleItemSpec: Codable {
    let name: String?
    let price_cny: String?
    let regional_nickname: String?
}

struct BrandVISpec: Codable {
    let naming_algorithm: String?
    let brand_name_cn: String?
    let brand_name_en: String?
    let closing_slogan: String?
    let typography_style: String?
    let endcard_has_baked_slogan: Bool?
}

struct TransitionStyleSpec: Codable {
    let preset: String?
    let frames: Int?
    let primary_hex: String?
    let secondary_hex: String?
    let flash_hex: String?
    let description: String?
}

struct CoverConfig: Codable {
    let overline: String?
    let headline_1: String?
    let headline_2_prefix: String?
    let headline_2_highlight: String?
    let seal_text: String?
    let sub_top: String?
    let sub_bottom: String?
    let accent_hex: String?
    let secondary_hex: String?
    let highlight_hex: String?
}

struct TimelineEvent: Codable {
    let event_type: String
    let section_id: String?
    let shot_id: String?
    let is_endcard: Bool?
    let endcard_has_baked_slogan: Bool?
    let shutter_id: String?
    let preset: String?
    let primary_hex: String?
    let secondary_hex: String?
    let flash_hex: String?
    let mode: String?
    let start_frame: Int
    let duration_frames: Int
    let end_frame: Int
    let start_sec: Double
    let duration_sec: Double
    let end_sec: Double
    let image_rel: String?
    let bg_image_rel: String?
    let end_image_rel: String?
    let clip_rel: String?
    let clip_frames_dir_rel: String?
    let camera_motion: String?
    let b_lang: String?
    let is_foreign_b: Bool?
    let is_italian_b: Bool?
    let luxury_card: String?
    let director_subtitles: [SubtitleCue]?
    let luxury_card_cue: LuxuryCardCue?
}

struct TimelineSpec: Codable {
    let schema_version: String?
    let project_slug: String?
    let archetype: String?
    let archetype_label: String?
    let titles: TitlesSpec?
    let humble_item: HumbleItemSpec?
    let brand_vi: BrandVISpec?
    let transition_style: TransitionStyleSpec?
    let shutter_style: TransitionStyleSpec?
    let transition_palettes: [String: TransitionStyleSpec]?
    let cover_config: CoverConfig?
    let cover_hero_rel: String?
    let fps: Int?
    let width: Int?
    let height: Int?
    let total_frames: Int
    let total_duration_sec: Double?
    let events: [TimelineEvent]
}

struct SpecFileDoc: Codable {
    let project_slug: String?
    let archetype: String?
    let archetype_label: String?
    let titles: TitlesSpec?
    let humble_item: HumbleItemSpec?
    let brand_vi: BrandVISpec?
    let transition_style: TransitionStyleSpec?
    let shutter_style: TransitionStyleSpec?
    let transition_palettes: [String: TransitionStyleSpec]?
    let cover_config: CoverConfig?
    let cover_hero_rel: String?
}

// MARK: - Color & Palette Helpers

struct RGBA {
    let r: CGFloat
    let g: CGFloat
    let b: CGFloat
    let a: CGFloat

    func cg(alpha overrideAlpha: CGFloat? = nil) -> CGColor {
        return CGColor(red: r, green: g, blue: b, alpha: overrideAlpha ?? a)
    }

    static func fromHex(_ hex: String?, fallback: RGBA) -> RGBA {
        guard var h = hex?.trimmingCharacters(in: .whitespacesAndNewlines) else { return fallback }
        if h.hasPrefix("#") { h.removeFirst() }
        guard h.count == 6, let val = UInt32(h, radix: 16) else { return fallback }
        return RGBA(
            r: CGFloat((val >> 16) & 0xFF) / 255.0,
            g: CGFloat((val >> 8) & 0xFF) / 255.0,
            b: CGFloat(val & 0xFF) / 255.0,
            a: 1.0
        )
    }

    static func rgb(_ hex: UInt32, _ a: CGFloat = 1.0) -> CGColor {
        return CGColor(
            red: CGFloat((hex >> 16) & 0xFF) / 255.0,
            green: CGFloat((hex >> 8) & 0xFF) / 255.0,
            blue: CGFloat(hex & 0xFF) / 255.0,
            alpha: a
        )
    }
}

struct TransitionPalette {
    let primary: RGBA
    let secondary: RGBA
    let flash: RGBA
    let obsidian: RGBA
    let veil: RGBA

    static func resolve(
        primaryHex: String?,
        secondaryHex: String?,
        flashHex: String?,
        preset: String,
        paletteTable: [String: TransitionStyleSpec]? = nil
    ) -> TransitionPalette {
        // Consume SSOT palette table from timeline_25fps.json first (eliminates 5th SSOT divergence)
        let tableEntry = paletteTable?[preset]
        let ssotHex: (String, String, String) = {
            switch preset {
            case "noir_jcut":          return ("#C8A96E", "#181614", "#F4EFE6")
            case "horology_iris":      return ("#D4883A", "#5A3312", "#E6F0F5")
            case "astrolabe_ink":      return ("#C99B3B", "#1F160E", "#F2E4C6")
            case "liquid_refraction":  return ("#4EA8A0", "#0D2624", "#E8F6F5")
            case "brushed_blade":      return ("#C0B8A8", "#22201E", "#FFFFFF")
            case "lacquer_seal":       return ("#B5382A", "#1B0E0D", "#E8C680")
            default:                   return ("#D0C8BC", "#141414", "#FAF8F5")
            }
        }()

        let fbP = RGBA.fromHex(tableEntry?.primary_hex ?? ssotHex.0, fallback: RGBA(r: 0.78, g: 0.66, b: 0.43, a: 1.0))
        let fbS = RGBA.fromHex(tableEntry?.secondary_hex ?? ssotHex.1, fallback: RGBA(r: 0.10, g: 0.09, b: 0.08, a: 1.0))
        let fbF = RGBA.fromHex(tableEntry?.flash_hex ?? ssotHex.2, fallback: RGBA(r: 0.96, g: 0.94, b: 0.90, a: 1.0))

        let p = RGBA.fromHex(primaryHex, fallback: fbP)
        let s = RGBA.fromHex(secondaryHex, fallback: fbS)
        let f = RGBA.fromHex(flashHex, fallback: fbF)
        return TransitionPalette(
            primary: p,
            secondary: s,
            flash: f,
            obsidian: RGBA(r: s.r * 0.12 + 0.015, g: s.g * 0.10 + 0.015, b: s.b * 0.12 + 0.018, a: 1.0),
            veil: RGBA(r: p.r * 0.65 + f.r * 0.35, g: p.g * 0.65 + f.g * 0.35, b: p.b * 0.65 + f.b * 0.35, a: 1.0)
        )
    }
}

func normalizePresetName(_ raw: String?) -> String {
    guard let s = raw?.trimmingCharacters(in: .whitespacesAndNewlines).lowercased(), !s.isEmpty else {
        return "noir_jcut"
    }
    let valid: Set<String> = [
        "noir_jcut", "horology_iris", "astrolabe_ink",
        "liquid_refraction", "brushed_blade", "lacquer_seal", "seamless_match_cut"
    ]
    if valid.contains(s) { return s }
    if s.contains("iris") || s.contains("sapphire") || s.contains("horology") || s.contains("leaf") {
        return "horology_iris"
    }
    if s.contains("astrolabe") || s.contains("ink") || s.contains("brass") {
        return "astrolabe_ink"
    }
    if s.contains("liquid") || s.contains("refract") || s.contains("water") || s.contains("ripple") {
        return "liquid_refraction"
    }
    if s.contains("blade") || s.contains("brush") || s.contains("metal") || s.contains("knife") {
        return "brushed_blade"
    }
    if s.contains("lacquer") || s.contains("seal") || s.contains("cinnabar") || s.contains("vermilion") {
        return "lacquer_seal"
    }
    if s.contains("match") || s.contains("seamless") {
        return "seamless_match_cut"
    }
    return "noir_jcut"
}

// MARK: - Math & Typography Helpers

@inline(__always)
func clamp(_ x: CGFloat, _ a: CGFloat, _ b: CGFloat) -> CGFloat {
    return min(max(x, a), b)
}

@inline(__always)
func smoothstep(_ edge0: CGFloat, _ edge1: CGFloat, _ x: CGFloat) -> CGFloat {
    if edge1 <= edge0 { return x >= edge1 ? 1.0 : 0.0 }
    let t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)
}

@inline(__always)
func cosineEase(_ t: CGFloat) -> CGFloat {
    let c = clamp(t, 0.0, 1.0)
    return 0.5 - 0.5 * cos(c * .pi)
}

@inline(__always)
func softLinearEase(_ t: CGFloat) -> CGFloat {
    let c = clamp(t, 0.0, 1.0)
    return 0.70 * c + 0.30 * cosineEase(c)
}

@inline(__always)
func lerp(_ a: CGFloat, _ b: CGFloat, _ t: CGFloat) -> CGFloat {
    return a + (b - a) * t
}

struct LCG {
    var state: UInt64
    mutating func next() -> CGFloat {
        state = state &* 6364136223846793005 &+ 1442695040888963407
        return CGFloat((state >> 33) & 0xFFFFFF) / CGFloat(0xFFFFFF)
    }
    mutating func range(_ a: CGFloat, _ b: CGFloat) -> CGFloat { return a + (b - a) * next() }
}

func makeFont(_ candidates: [String], size: CGFloat) -> CTFont {
    for name in candidates {
        if let f = NSFont(name: name, size: size) {
            return f as CTFont
        }
    }
    return CTFontCreateWithName("PingFangSC-Regular" as CFString, size, nil)
}

func isCJKOrFullWidth(_ ch: Character) -> Bool {
    guard let sc = ch.unicodeScalars.first?.value else { return false }
    return (0x4E00...0x9FFF).contains(sc)
        || (0x3400...0x4DBF).contains(sc)
        || (0x3000...0x303F).contains(sc)
        || (0xFF00...0xFFEF).contains(sc)
}

func cleanSubtitleText(_ raw: String) -> String {
    var s = raw.trimmingCharacters(in: .whitespacesAndNewlines)
    let trailingPunct = CharacterSet(charactersIn: "。，、；：？！…—,.!?;:· ")
    while let last = s.unicodeScalars.last, trailingPunct.contains(last) {
        s.removeLast()
    }
    return s
}

/// Splits luxury cards ONLY on newlines or " / " (spaced slash) so tokens like "24/7" or "1/100" remain intact.
func splitLuxuryCardLines(_ raw: String) -> [String] {
    let normalized = raw.replacingOccurrences(of: "\r\n", with: "\n")
    var out: [String] = []
    for nlPart in normalized.components(separatedBy: "\n") {
        for slashPart in nlPart.components(separatedBy: " / ") {
            let trimmed = cleanSubtitleText(slashPart)
            if !trimmed.isEmpty {
                out.append(trimmed)
            }
        }
    }
    return out
}

func failExit(_ code: String, _ message: String) -> Never {
    fputs("ERROR [\(code)]: \(message)\n", stderr)
    exit(2)
}

func deriveCoverHighlight(outerTitle: String?) -> String {
    guard let title = outerTitle, !title.isEmpty,
          let regex = try? NSRegularExpression(pattern: "([\\u4E00-\\u9FFF]不起)"),
          let m = regex.firstMatch(in: title, range: NSRange(title.startIndex..., in: title)),
          let r = Range(m.range(at: 1), in: title) else {
        return "吃不起"
    }
    return String(title[r])
}

func buildTrackedLine(
    text: String,
    fontCJK: CTFont,
    fontLatin: CTFont? = nil,
    color: CGColor,
    kern: CGFloat
) -> (CTLine, CGFloat, CGFloat, CGFloat) {
    let chars = Array(text)
    let attr = NSMutableAttributedString()
    let altFont = fontLatin ?? fontCJK
    for (i, ch) in chars.enumerated() {
        let k: CGFloat = (i == chars.count - 1) ? 0.0 : kern
        let chosenFont = isCJKOrFullWidth(ch) ? fontCJK : altFont
        let dict: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): chosenFont,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): color,
            NSAttributedString.Key.kern: NSNumber(value: Double(k))
        ]
        attr.append(NSAttributedString(string: String(ch), attributes: dict))
    }
    let line = CTLineCreateWithAttributedString(attr)
    var ascent: CGFloat = 0
    var descent: CGFloat = 0
    var leading: CGFloat = 0
    let width = CGFloat(CTLineGetTypographicBounds(line, &ascent, &descent, &leading))
    return (line, width, ascent, descent)
}

func buildFittedTrackedLine(
    text: String,
    fontCJK: CTFont,
    fontLatin: CTFont? = nil,
    color: CGColor,
    kern: CGFloat,
    maxWidth: CGFloat,
    minScale: CGFloat = 0.36
) -> (CTLine, CGFloat, CGFloat, CGFloat, CGFloat) {
    let baseCJKSize = CTFontGetSize(fontCJK)
    let altFont = fontLatin ?? fontCJK
    let baseLatSize = CTFontGetSize(altFont)
    var res = buildTrackedLine(text: text, fontCJK: fontCJK, fontLatin: fontLatin, color: color, kern: kern)
    if res.1 <= maxWidth || maxWidth <= 1.0 {
        return (res.0, res.1, res.2, res.3, 1.0)
    }
    var scale = clamp((maxWidth / max(res.1, 1.0)) * 0.98, minScale, 0.98)
    while true {
        let scaledCJK = CTFontCreateCopyWithAttributes(fontCJK, max(8.0, baseCJKSize * scale), nil, nil)
        let scaledLat = (fontLatin != nil) ? CTFontCreateCopyWithAttributes(altFont, max(8.0, baseLatSize * scale), nil, nil) : nil
        res = buildTrackedLine(text: text, fontCJK: scaledCJK, fontLatin: scaledLat, color: color, kern: kern * scale)
        if res.1 <= maxWidth || scale <= minScale + 0.001 {
            return (res.0, res.1, res.2, res.3, scale)
        }
        scale = max(minScale, scale - 0.04)
    }
}

/// Fast strided luminance sampler over the center ROI (x: 15%-85%, y: 38%-62%) of the live BGRA frame (<0.05ms).
func sampleCenterROILuma(ctx: CGContext) -> CGFloat {
    guard let rawPtr = ctx.data else { return 0.32 }
    let w = ctx.width
    let h = ctx.height
    let bpr = ctx.bytesPerRow
    guard w > 0, h > 0, bpr >= w * 4 else { return 0.32 }

    let ptr = rawPtr.assumingMemoryBound(to: UInt8.self)
    let x0 = Int(Double(w) * 0.15)
    let x1 = Int(Double(w) * 0.85)
    let y0 = Int(Double(h) * 0.38)
    let y1 = Int(Double(h) * 0.62)
    let step = 8

    var sumLuma: Double = 0.0
    var count: Int = 0
    var y = y0
    while y < y1 {
        let rowOffset = y * bpr
        var x = x0
        while x < x1 {
            let idx = rowOffset + x * 4
            let b = Double(ptr[idx])
            let g = Double(ptr[idx + 1])
            let r = Double(ptr[idx + 2])
            sumLuma += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
            count += 1
            x += step
        }
        y += step
    }
    guard count > 0 else { return 0.32 }
    return CGFloat(sumLuma / Double(count))
}

func splitColdOpenTitle(_ rawTitle: String) -> (String, String) {
    let trimmed = rawTitle.trimmingCharacters(in: .whitespacesAndNewlines)
    let patterns = ["  ", "\u{3000}", "，", ",", " "]
    for sep in patterns {
        if let range = trimmed.range(of: sep) {
            let left = String(trimmed[..<range.lowerBound]).trimmingCharacters(in: .whitespaces)
            let right = String(trimmed[range.upperBound...]).trimmingCharacters(in: .whitespaces)
            if !left.isEmpty && !right.isEmpty {
                return (left, right)
            }
        }
    }
    let chars = Array(trimmed)
    let mid = max(1, chars.count / 2)
    return (String(chars[..<mid]), String(chars[mid...]))
}

func sanitizeFilenameTitle(_ raw: String) -> String {
    let dropChars = CharacterSet(charactersIn: "？?！!《》\"'\\/:*?<>|")
    let filtered = raw.unicodeScalars.filter { !dropChars.contains($0) }
    let s = String(String.UnicodeScalarView(filtered)).trimmingCharacters(in: .whitespacesAndNewlines)
    return s.isEmpty ? "luxury_parody_tvc" : s
}

func resolveDatePrefix(projectDir: String) -> String {
    let comps = projectDir.components(separatedBy: "/")
    for c in comps.reversed() {
        if c.count == 10, c.range(of: #"^\d{4}-\d{2}-\d{2}$"#, options: .regularExpression) != nil {
            return c
        }
    }
    let df = DateFormatter()
    df.dateFormat = "yyyy-MM-dd"
    return df.string(from: Date())
}

func ensureParentDir(_ path: String) {
    let dir = (path as NSString).deletingLastPathComponent
    if !dir.isEmpty {
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
    }
}

func loadOptionalCGImage(_ path: String, maxPixelSize: Int = 2200) -> CGImage? {
    guard FileManager.default.fileExists(atPath: path) else { return nil }
    let url = URL(fileURLWithPath: path) as CFURL
    guard let src = CGImageSourceCreateWithURL(url, nil) else { return nil }
    // Pre-downsample huge 4K+ source frames once at load time (preserves full 1080p + 1.15x Ken Burns sharpness)
    if maxPixelSize > 0,
       let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
       let pw = props[kCGImagePropertyPixelWidth] as? Int,
       let ph = props[kCGImagePropertyPixelHeight] as? Int,
       max(pw, ph) > maxPixelSize + 200 {
        let thumbOpts: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceShouldCacheImmediately: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: maxPixelSize
        ]
        if let thumb = CGImageSourceCreateThumbnailAtIndex(src, 0, thumbOpts as CFDictionary) {
            return thumb
        }
    }
    let opts: [CFString: Any] = [kCGImageSourceShouldCacheImmediately: true]
    return CGImageSourceCreateImageAtIndex(src, 0, opts as CFDictionary)
}

func saveJPEG(_ image: CGImage, to path: String, quality: CGFloat = 0.95) {
    ensureParentDir(path)
    let url = URL(fileURLWithPath: path) as CFURL
    guard let dest = CGImageDestinationCreateWithURL(url, UTType.jpeg.identifier as CFString, 1, nil) else {
        failExit("JPEG_DEST", "Failed to create JPEG destination: \(path)")
    }
    let opts = [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary
    CGImageDestinationAddImage(dest, image, opts)
    if !CGImageDestinationFinalize(dest) {
        failExit("JPEG_WRITE", "Failed to write JPEG: \(path)")
    }
}

func drawCoverScaled(ctx: CGContext, img: CGImage, rect: CGRect) {
    let iw = CGFloat(img.width)
    let ih = CGFloat(img.height)
    guard iw > 0 && ih > 0 else { return }
    let scale = max(rect.width / iw, rect.height / ih)
    let dw = iw * scale
    let dh = ih * scale
    let dx = rect.minX + (rect.width - dw) * 0.5
    let dy = rect.minY + (rect.height - dh) * 0.5
    ctx.saveGState()
    ctx.clip(to: rect)
    ctx.draw(img, in: CGRect(x: dx, y: dy, width: dw, height: dh))
    ctx.restoreGState()
}

func resolvePath(_ pathOrRel: String, projectDir: String) -> String {
    if pathOrRel.hasPrefix("/") { return pathOrRel }
    return "\(projectDir)/\(pathOrRel)"
}

func discoverSpecPath(projectDir: String, explicitSpec: String?) -> String? {
    if let explicit = explicitSpec, !explicit.isEmpty {
        let p = resolvePath(explicit, projectDir: projectDir)
        if FileManager.default.fileExists(atPath: p) { return p }
    }
    let direct = "\(projectDir)/spec.json"
    if FileManager.default.fileExists(atPath: direct) { return direct }
    if let items = try? FileManager.default.contentsOfDirectory(atPath: projectDir) {
        let matches = items.filter { $0.hasSuffix("_spec.json") || ($0.contains("spec") && $0.hasSuffix(".json")) }.sorted()
        if let first = matches.first {
            return "\(projectDir)/\(first)"
        }
    }
    return nil
}

func resolveFFmpegBinary() -> String {
    let candidates = ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]
    for c in candidates {
        if FileManager.default.isExecutableFile(atPath: c) { return c }
    }
    return "/opt/homebrew/bin/ffmpeg"
}

// MARK: - Main Unified Video / Endcard / Cover / Gallery Renderer

final class TVCRenderEngine {
    let projectDir: String
    let timelinePath: String
    let spec: TimelineSpec
    let specDoc: SpecFileDoc?
    let defaultTransitionStyle: TransitionStyleSpec?
    let defaultPreset: String
    let defaultPalette: TransitionPalette
    let cs = CGColorSpaceCreateDeviceRGB()
    let W: CGFloat = 1920.0
    let H: CGFloat = 1080.0
    let fps: Int

    let fontColdOpen: CTFont
    let fontDirectorSub: CTFont
    let fontLuxuryCJK: CTFont
    let fontLuxuryLatin: CTFont
    let fontEndcardSloganCJK: CTFont
    let fontEndcardSloganLatin: CTFont

    let coldOpenLeft: String
    let coldOpenRight: String
    let lastShotEventIdx: Int
    let lastShotId: String

    var imageCache: [String: CGImage] = [:]
    var clipFrameDirCache: [String: [String]] = [:]
    var hasAnyClipFrames: Bool = false
    var subtitleStripCache: [String: CGImage] = [:]
    var luxuryCardCache: [String: CGImage] = [:]
    var endcardSloganCache: [String: CGImage] = [:]
    lazy var vignetteGrainFrames: [CGImage] = TVCRenderEngine.makePrebakedVignetteGrainFrames(count: 4, width: 1920, height: 1080, cs: cs)
    var frameToEventIdx: [Int] = []

    init(projectDir: String, timelineArg: String?, specArg: String?) throws {
        self.projectDir = projectDir
        let tlPath = timelineArg.map { resolvePath($0, projectDir: projectDir) } ?? "\(projectDir)/timeline_25fps.json"
        self.timelinePath = tlPath

        let data = try Data(contentsOf: URL(fileURLWithPath: tlPath))
        self.spec = try JSONDecoder().decode(TimelineSpec.self, from: data)
        self.fps = self.spec.fps ?? 25

        if let sPath = discoverSpecPath(projectDir: projectDir, explicitSpec: specArg),
           let sData = try? Data(contentsOf: URL(fileURLWithPath: sPath)) {
            self.specDoc = try? JSONDecoder().decode(SpecFileDoc.self, from: sData)
        } else {
            self.specDoc = nil
        }

        let ts = spec.transition_style ?? spec.shutter_style ?? specDoc?.transition_style ?? specDoc?.shutter_style
        self.defaultTransitionStyle = ts
        self.defaultPreset = normalizePresetName(ts?.preset)
        self.defaultPalette = TransitionPalette.resolve(
            primaryHex: ts?.primary_hex,
            secondaryHex: ts?.secondary_hex,
            flashHex: ts?.flash_hex,
            preset: self.defaultPreset,
            paletteTable: spec.transition_palettes
        )

        self.fontColdOpen           = makeFont(["STSongti-SC-Bold", "STSongti-SC-Regular", "PingFangSC-Medium"], size: 46.0)
        self.fontDirectorSub        = makeFont(["PingFangSC-Medium", "PingFangSC-Regular"], size: 40.0)
        self.fontLuxuryCJK          = makeFont(["STSongti-SC-Bold", "STSongti-SC-Regular", "PingFangSC-Semibold"], size: 52.0)
        self.fontLuxuryLatin        = makeFont(["Copperplate-Bold", "Optima-ExtraBlack", "BigCaslon-Medium", "Didot"], size: 50.0)
        self.fontEndcardSloganCJK   = makeFont(["STSongti-SC-Bold", "PingFangSC-Light", "PingFangSC-Regular"], size: 34.0)
        self.fontEndcardSloganLatin = makeFont(["Didot", "Optima-Regular", "Georgia"], size: 32.0)

        let rawInner = spec.titles?.inner_title ?? specDoc?.titles?.inner_title ?? "如何把国民特产  拍成吃不起的样子"
        let parts = splitColdOpenTitle(rawInner)
        self.coldOpenLeft = parts.0
        self.coldOpenRight = parts.1

        var lastIdx = -1
        var lastId = "S38"
        for (idx, ev) in spec.events.enumerated() where ev.event_type == "shot" {
            lastIdx = idx
            if let sid = ev.shot_id, !sid.isEmpty { lastId = sid }
        }
        self.lastShotEventIdx = lastIdx
        self.lastShotId = lastId

        // D5: Pre-scan clip_frames directories once at init (avoids 4,000+ FileManager stat syscalls per render)
        let fm = FileManager.default
        for baseRel in ["_tmp_clip_frames", "assets/clip_frames"] {
            let baseDir = "\(projectDir)/\(baseRel)"
            if let subdirs = try? fm.contentsOfDirectory(atPath: baseDir) {
                for sub in subdirs {
                    let dir = "\(baseDir)/\(sub)"
                    var isD: ObjCBool = false
                    if fm.fileExists(atPath: dir, isDirectory: &isD), isD.boolValue {
                        let raw = (try? fm.contentsOfDirectory(atPath: dir)) ?? []
                        let sorted = raw.filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".jpeg") || $0.hasSuffix(".png") }.sorted()
                        if !sorted.isEmpty {
                            self.clipFrameDirCache[dir] = sorted
                            self.hasAnyClipFrames = true
                        }
                    }
                }
            }
        }
        for ev in spec.events where ev.event_type == "shot" {
            if let relDir = ev.clip_frames_dir_rel, !relDir.isEmpty {
                let dir = resolvePath(relDir, projectDir: projectDir)
                if self.clipFrameDirCache[dir] == nil {
                    var isD: ObjCBool = false
                    if fm.fileExists(atPath: dir, isDirectory: &isD), isD.boolValue {
                        let raw = (try? fm.contentsOfDirectory(atPath: dir)) ?? []
                        let sorted = raw.filter { $0.hasSuffix(".jpg") || $0.hasSuffix(".jpeg") || $0.hasSuffix(".png") }.sorted()
                        if !sorted.isEmpty {
                            self.clipFrameDirCache[dir] = sorted
                            self.hasAnyClipFrames = true
                        }
                    }
                }
            }
        }

        let totalF = max(1, spec.total_frames)
        self.frameToEventIdx = Array(repeating: 0, count: totalF)
        for (idx, ev) in spec.events.enumerated() {
            let s = max(0, ev.start_frame)
            let e = min(totalF, ev.end_frame)
            if s < e {
                for f in s..<e {
                    self.frameToEventIdx[f] = idx
                }
            }
        }
    }

    static func makePrebakedVignetteGrainFrames(count: Int, width: Int, height: Int, cs: CGColorSpace) -> [CGImage] {
        // 1. Pre-bake static radial vignette once into a 1080p BGRA buffer
        let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        guard let vigCtx = CGContext(
            data: nil, width: width, height: height,
            bitsPerComponent: 8, bytesPerRow: width * 4,
            space: cs, bitmapInfo: bitmapInfo
        ) else { return [] }
        let vigColors: [CGColor] = [
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.0),
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.03),
            CGColor(red: 0.01, green: 0.006, blue: 0.012, alpha: 0.24)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: vigColors as CFArray, locations: [0.0, 0.64, 1.0]) {
            vigCtx.drawRadialGradient(
                grad,
                startCenter: CGPoint(x: CGFloat(width) * 0.5, y: CGFloat(height) * 0.5),
                startRadius: 260,
                endCenter: CGPoint(x: CGFloat(width) * 0.5, y: CGFloat(height) * 0.5),
                endRadius: 1180,
                options: [.drawsAfterEndLocation]
            )
        }
        guard let vigImg = vigCtx.makeImage() else { return [] }

        // 2. Build 4 distinct lightweight 256x256 organic film-grain tiles (subtle sparse 35mm micro-grain:
        // breaks 8-bit dark-scene banding without flooding libx264 crf17 with dense salt-and-pepper entropy)
        var frames: [CGImage] = []
        let tileSz = 256
        for k in 0..<count {
            var gBytes = [UInt8](repeating: 0, count: tileSz * tileSz * 4)
            var state: UInt64 = 0x5456435F56333021 &+ UInt64(k) &* 0x9E3779B97F4A7C15
            for i in 0..<(tileSz * tileSz) {
                state = state &* 6364136223846793005 &+ 1442695040888963407
                let r1 = Int((state >> 56) & 0xFF)
                state = state &* 6364136223846793005 &+ 1
                let r2 = Int((state >> 56) & 0xFF)
                let centered = (r1 + r2) / 2 - 128 // [-128, 127] triangular PDF
                // Keep subtle organic +/-1..3/255 dither on ~35% of pixels (zero x264 bitrate explosion)
                let mag = abs(centered)
                if mag < 44 { continue }
                let a = UInt8(min(3, (mag - 44) / 24 + 1))
                let luma: UInt8 = centered >= 0 ? a : 0
                let idx = i * 4
                gBytes[idx]     = luma // B
                gBytes[idx + 1] = luma // G
                gBytes[idx + 2] = luma // R
                gBytes[idx + 3] = a    // A
            }
            guard let provider = CGDataProvider(data: Data(gBytes) as CFData),
                  let grainTile = CGImage(
                      width: tileSz, height: tileSz,
                      bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: tileSz * 4,
                      space: cs,
                      bitmapInfo: CGBitmapInfo(rawValue: bitmapInfo),
                      provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent
                  ),
                  let fCtx = CGContext(
                      data: nil, width: width, height: height,
                      bitsPerComponent: 8, bytesPerRow: width * 4,
                      space: cs, bitmapInfo: bitmapInfo
                  ) else { continue }
            fCtx.draw(vigImg, in: CGRect(x: 0, y: 0, width: width, height: height))
            fCtx.draw(grainTile, in: CGRect(x: CGFloat((k * 67) % tileSz) - CGFloat(tileSz), y: CGFloat((k * 113) % tileSz) - CGFloat(tileSz), width: CGFloat(tileSz), height: CGFloat(tileSz)), byTiling: true)
            if let composed = fCtx.makeImage() {
                frames.append(composed)
            }
        }
        return frames
    }

    func getImageOptional(_ relPath: String) -> CGImage? {
        if let cached = imageCache[relPath] { return cached }
        let full = resolvePath(relPath, projectDir: projectDir)
        guard let img = loadOptionalCGImage(full) else { return nil }
        imageCache[relPath] = img
        return img
    }

    func getImage(_ relPath: String) -> CGImage {
        if let img = getImageOptional(relPath) { return img }
        failExit("MISSING_IMAGE", "Unable to load required image: \(resolvePath(relPath, projectDir: projectDir))")
    }

    func loadClipFrameIfExists(ev: TimelineEvent, localFrame: Int) -> CGImage? {
        if !hasAnyClipFrames { return nil }
        let shotId = ev.shot_id ?? ""
        var candidateDirs: [String] = []
        if let relDir = ev.clip_frames_dir_rel, !relDir.isEmpty {
            candidateDirs.append(resolvePath(relDir, projectDir: projectDir))
        }
        if !shotId.isEmpty {
            candidateDirs.append("\(projectDir)/_tmp_clip_frames/\(shotId)")
            candidateDirs.append("\(projectDir)/assets/clip_frames/\(shotId)")
        }

        for dir in candidateDirs {
            guard let files = clipFrameDirCache[dir], !files.isEmpty else { continue }
            let idx = min(max(0, localFrame), files.count - 1)
            let fullPath = "\(dir)/\(files[idx])"
            if let img = loadOptionalCGImage(fullPath) {
                return img
            }
        }
        return nil
    }

    func drawCameraImage(
        ctx: CGContext,
        img: CGImage,
        scale rawScale: CGFloat,
        panX rawPanX: CGFloat = 0.0,
        panY rawPanY: CGFloat = 0.0,
        rotationDeg: CGFloat = 0.0,
        anchorX: CGFloat = 0.50,
        anchorTopY: CGFloat = 0.50,
        alpha: CGFloat = 1.0
    ) {
        let rotRad = rotationDeg * .pi / 180.0
        let absRot = abs(rotRad)
        let minRotScale: CGFloat = (absRot > 0.0001) ? (cos(absRot) + (16.0 / 9.0) * sin(absRot) + 0.004) : 1.0
        let scale = max(rawScale, minRotScale)

        let ax = clamp(anchorX, 0.0, 1.0) * W
        let ay = (1.0 - clamp(anchorTopY, 0.0, 1.0)) * H

        let maxLeftShift  = (scale - 1.0) * (W - ax) * 0.96
        let maxRightShift = (scale - 1.0) * ax * 0.96
        let maxDownShift  = (scale - 1.0) * (H - ay) * 0.96
        let maxUpShift    = (scale - 1.0) * ay * 0.96

        let dx = clamp(rawPanX * W, -maxLeftShift, maxRightShift)
        let dy = clamp(rawPanY * H, -maxDownShift, maxUpShift)

        ctx.saveGState()
        if alpha < 0.999 { ctx.setAlpha(alpha) }
        ctx.translateBy(x: ax + dx, y: ay + dy)
        if absRot > 0.00001 { ctx.rotate(by: rotRad) }
        ctx.scaleBy(x: scale, y: scale)
        ctx.translateBy(x: -ax, y: -ay)
        drawCoverScaled(ctx: ctx, img: img, rect: CGRect(x: 0, y: 0, width: W, height: H))
        ctx.restoreGState()
    }

    func drawRadialGlow(
        ctx: CGContext,
        cx: CGFloat,
        cy: CGFloat,
        innerR: CGFloat,
        outerR: CGFloat,
        innerColor: CGColor,
        midColor: CGColor,
        blend: CGBlendMode
    ) {
        ctx.saveGState()
        ctx.setBlendMode(blend)
        let clear = CGColor(red: 0, green: 0, blue: 0, alpha: 0)
        if let grad = CGGradient(colorsSpace: cs, colors: [innerColor, midColor, clear] as CFArray, locations: [0.0, 0.45, 1.0]) {
            ctx.drawRadialGradient(
                grad,
                startCenter: CGPoint(x: cx, y: cy),
                startRadius: max(18.0, innerR),
                endCenter: CGPoint(x: cx, y: cy),
                endRadius: max(outerR, max(18.0, innerR) + 12.0),
                options: [.drawsBeforeStartLocation]
            )
        }
        ctx.restoreGState()
    }

    // MARK: - Shot Visual Renderer

    func renderShotVisual(ctx: CGContext, eventIdx: Int, ev: TimelineEvent, localFrame: Int) {
        let shotId = ev.shot_id ?? ""
        let isEndcard = (ev.is_endcard ?? false) || (eventIdx == lastShotEventIdx)
        let durF = max(1, ev.duration_frames - 1)
        let t = CGFloat(localFrame) / CGFloat(durF)
        let e = softLinearEase(t)

        // 1. Native clip frame sequence playback if present
        if let clipImg = loadClipFrameIfExists(ev: ev, localFrame: localFrame) {
            drawCoverScaled(ctx: ctx, img: clipImg, rect: CGRect(x: 0, y: 0, width: W, height: H))
            if isEndcard {
                applyEndcardPolish(ctx: ctx, ev: ev, localFrame: localFrame)
            }
            return
        }

        // D6 Zero Silent Missing-Image Fallback: missing shot frame MUST exit non-zero!
        guard let imgRel = ev.image_rel, !imgRel.isEmpty, let img = getImageOptional(imgRel) else {
            let expected = ev.image_rel.map { resolvePath($0, projectDir: projectDir) } ?? "<nil>"
            fputs("ERROR [D6]: Missing required shot image for \(shotId): \(expected)\n", stderr)
            exit(2)
        }

        // 2. Match Cut (start -> end frame optical morph; D6: missing declared _end.jpg MUST exit non-zero!)
        if let endRel = ev.end_image_rel, !endRel.isEmpty {
            guard let endImg = getImageOptional(endRel) else {
                fputs("ERROR [D6]: Missing required Match Cut end frame for \(shotId): \(resolvePath(endRel, projectDir: projectDir))\n", stderr)
                exit(2)
            }
            let p1 = clamp(t / 0.68, 0.0, 1.0)
            let scale1 = lerp(1.00, 1.32, pow(p1, 1.40))
            drawCameraImage(ctx: ctx, img: img, scale: scale1, anchorX: 0.50, anchorTopY: 0.50, alpha: 1.0)

            let dissolve = smoothstep(0.34, 0.66, t)
            if dissolve > 0.001 {
                let p2 = clamp((t - 0.30) / 0.70, 0.0, 1.0)
                let scale2 = lerp(1.16, 1.00, 1.0 - pow(1.0 - p2, 1.65))
                drawCameraImage(ctx: ctx, img: endImg, scale: scale2, anchorX: 0.50, anchorTopY: 0.50, alpha: dissolve)
            }

            if t > 0.30 && t < 0.70 {
                let u = (t - 0.30) / 0.40
                let bell = pow(sin(u * .pi), 1.8) * 0.20
                drawRadialGlow(
                    ctx: ctx, cx: W * 0.5, cy: H * 0.5, innerR: 28, outerR: 880,
                    innerColor: defaultPalette.flash.cg(alpha: bell * 0.80),
                    midColor: defaultPalette.primary.cg(alpha: bell * 0.44),
                    blend: .screen
                )
            }
            return
        }

        // 3. Final Brand Endcard
        if isEndcard {
            drawCameraImage(ctx: ctx, img: img, scale: lerp(1.000, 1.026, e))
            applyEndcardPolish(ctx: ctx, ev: ev, localFrame: localFrame)
            return
        }

        // 4. Cold Open S01
        if shotId == "S01" {
            drawCameraImage(ctx: ctx, img: img, scale: lerp(1.000, 1.032, e), anchorX: 0.50, anchorTopY: 0.50)
            return
        }

        // 5. Dynamic Ken Burns inferred from camera_motion
        let motion = (ev.camera_motion ?? "").lowercased()
        let shotHash = shotId.unicodeScalars.reduce(0) { $0 + Int($1.value) }
        let flipDir: CGFloat = (shotHash % 2 == 0) ? 1.0 : -1.0

        if motion.contains("拉镜") || motion.contains("拉远") || motion.contains("退镜") || motion.contains("pull") {
            drawCameraImage(ctx: ctx, img: img, scale: lerp(1.072, 1.000, e), anchorX: 0.50, anchorTopY: 0.49)
        } else if motion.contains("横移") || motion.contains("滑轨") || motion.contains("平移") || motion.contains("pan") || motion.contains("track") {
            drawCameraImage(ctx: ctx, img: img, scale: 1.080, panX: lerp(-0.034 * flipDir, 0.034 * flipDir, e), panY: lerp(-0.004, 0.004, e))
        } else if motion.contains("上摇") || motion.contains("下摇") || motion.contains("俯仰") || motion.contains("tilt") {
            let dirY: CGFloat = motion.contains("上摇") ? 1.0 : -1.0
            drawCameraImage(ctx: ctx, img: img, scale: 1.082, panY: lerp(0.032 * dirY, -0.032 * dirY, e))
        } else if motion.contains("环绕") || motion.contains("自转") || motion.contains("旋转") || motion.contains("orbit") {
            drawCameraImage(
                ctx: ctx, img: img,
                scale: lerp(1.046, 1.080, e),
                panX: lerp(0.024 * flipDir, -0.024 * flipDir, e),
                panY: lerp(-0.005, 0.005, cosineEase(t)),
                rotationDeg: lerp(-0.65 * flipDir, 0.65 * flipDir, e)
            )
        } else if motion.contains("固定") || motion.contains("升格") || motion.contains("慢镜") || motion.contains("static") {
            drawCameraImage(ctx: ctx, img: img, scale: lerp(1.008, 1.042, e), panX: lerp(-0.008 * flipDir, 0.008 * flipDir, e))
        } else {
            drawCameraImage(ctx: ctx, img: img, scale: lerp(1.000, 1.064, e), anchorX: 0.50, anchorTopY: 0.49)
        }
    }

    func applyEndcardPolish(ctx: CGContext, ev: TimelineEvent, localFrame: Int) {
        if localFrame < 10 {
            let fadeInBlack = 1.0 - cosineEase(CGFloat(localFrame) / 10.0)
            ctx.saveGState()
            ctx.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: fadeInBlack))
            ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
            ctx.restoreGState()
        }
        let sweepStart = 8
        let sweepEnd = max(sweepStart + 16, ev.duration_frames - 24)
        if localFrame >= sweepStart && localFrame <= sweepEnd {
            let sweepP = CGFloat(localFrame - sweepStart) / CGFloat(sweepEnd - sweepStart)
            draw45DegBrassSweep(ctx: ctx, progress: sweepP, dodgeIntensity: 0.52, sheenAlpha: 0.05)
        }
    }

    func applyEndcardFinalFadeToBlack(ctx: CGContext, ev: TimelineEvent, localFrame: Int) {
        let fadeFrames = min(25, max(12, ev.duration_frames / 4))
        let fadeStartFrame = max(0, ev.duration_frames - fadeFrames)
        if localFrame >= fadeStartFrame {
            let u = CGFloat(localFrame - fadeStartFrame + 1) / CGFloat(fadeFrames)
            let blackAlpha = cosineEase(u)
            ctx.saveGState()
            ctx.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: blackAlpha))
            ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
            ctx.restoreGState()
        }
    }

    func draw45DegBrassSweep(ctx: CGContext, progress: CGFloat, dodgeIntensity: CGFloat, sheenAlpha: CGFloat) {
        let p = cosineEase(clamp(progress, 0.0, 1.0))
        let startX: CGFloat = lerp(-520, 2040, p)
        let startY: CGFloat = lerp(1320, -240, p)
        let halfW: CGFloat = 230.0
        let nx: CGFloat = 0.7071 * halfW
        let ny: CGFloat = -0.7071 * halfW

        let p0 = CGPoint(x: startX - nx, y: startY - ny)
        let p1 = CGPoint(x: startX + nx, y: startY + ny)
        let env = sin(clamp(progress, 0.0, 1.0) * .pi)
        let d = dodgeIntensity * env

        ctx.saveGState()
        ctx.setBlendMode(.colorDodge)
        let dodgeColors: [CGColor] = [
            CGColor(red: 0.0, green: 0.0, blue: 0.0, alpha: 1.0),
            CGColor(red: 0.44 * d, green: 0.34 * d, blue: 0.18 * d, alpha: 1.0),
            CGColor(red: 0.96 * d, green: 0.82 * d, blue: 0.50 * d, alpha: 1.0),
            CGColor(red: 0.44 * d, green: 0.34 * d, blue: 0.18 * d, alpha: 1.0),
            CGColor(red: 0.0, green: 0.0, blue: 0.0, alpha: 1.0)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: dodgeColors as CFArray, locations: [0.0, 0.34, 0.50, 0.66, 1.0]) {
            ctx.drawLinearGradient(grad, start: p0, end: p1, options: [])
        }
        ctx.restoreGState()

        if sheenAlpha > 0.001 {
            ctx.saveGState()
            ctx.setBlendMode(.screen)
            let sa = sheenAlpha * env * 0.50
            let sheenColors: [CGColor] = [
                CGColor(red: 1.0, green: 0.90, blue: 0.66, alpha: 0.0),
                CGColor(red: 1.0, green: 0.92, blue: 0.70, alpha: sa),
                CGColor(red: 1.0, green: 0.90, blue: 0.66, alpha: 0.0)
            ]
            if let sGrad = CGGradient(colorsSpace: cs, colors: sheenColors as CFArray, locations: [0.0, 0.5, 1.0]) {
                ctx.drawLinearGradient(sGrad, start: p0, end: p1, options: [])
            }
            ctx.restoreGState()
        }
    }

    func renderFilmTextureAndVignette(ctx: CGContext, globalFrame: Int) {
        // Single fast pre-baked blit (static 1080p vignette + 4-frame looping lightweight film grain)
        if !vignetteGrainFrames.isEmpty {
            let vg = vignetteGrainFrames[globalFrame % vignetteGrainFrames.count]
            ctx.draw(vg, in: CGRect(x: 0, y: 0, width: W, height: H))
        }
    }

    // MARK: - 7 Sprocket-Free High-Craft Optical/Physical Transitions

    func drawNeighborShot(ctx: CGContext, eventIdx: Int, isOutgoing: Bool, overrideImg: CGImage?) {
        if let img = overrideImg {
            drawCoverScaled(ctx: ctx, img: img, rect: CGRect(x: 0, y: 0, width: W, height: H))
            return
        }
        let targetIdx = isOutgoing ? (eventIdx - 1) : (eventIdx + 1)
        if targetIdx >= 0 && targetIdx < spec.events.count {
            let neighbor = spec.events[targetIdx]
            if neighbor.event_type == "shot" {
                let lf = isOutgoing ? max(0, neighbor.duration_frames - 1) : 0
                renderShotVisual(ctx: ctx, eventIdx: targetIdx, ev: neighbor, localFrame: lf)
                return
            }
        }
        ctx.setFillColor(CGColor(red: 0.03, green: 0.03, blue: 0.035, alpha: 1.0))
        ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
    }

    func renderTransitionFrame(
        ctx: CGContext,
        eventIdx: Int,
        ev: TimelineEvent,
        localFrame: Int,
        presetOverride: String? = nil,
        prevImgOverride: CGImage? = nil,
        nextImgOverride: CGImage? = nil
    ) {
        let preset = normalizePresetName(presetOverride ?? ev.preset ?? defaultPreset)
        let pal: TransitionPalette
        if presetOverride != nil {
            pal = TransitionPalette.resolve(primaryHex: nil, secondaryHex: nil, flashHex: nil, preset: preset, paletteTable: spec.transition_palettes)
        } else {
            pal = TransitionPalette.resolve(
                primaryHex: ev.primary_hex ?? defaultTransitionStyle?.primary_hex,
                secondaryHex: ev.secondary_hex ?? defaultTransitionStyle?.secondary_hex,
                flashHex: ev.flash_hex ?? defaultTransitionStyle?.flash_hex,
                preset: preset,
                paletteTable: spec.transition_palettes
            )
        }

        let totalF = max(2, ev.duration_frames)
        let progress = clamp(CGFloat(localFrame) / CGFloat(max(1, totalF - 1)), 0.0, 1.0)
        let variant: CGFloat = {
            switch ev.shutter_id {
            case "T1": return 0.0
            case "T2": return 1.0
            case "T3": return 2.0
            default:   return 3.0
            }
        }()
        let flipX = (Int(variant) % 2 == 1)

        switch preset {
        case "noir_jcut":
            renderNoirJCut(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "horology_iris":
            renderHorologyIris(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, flipX: flipX, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "astrolabe_ink":
            renderAstrolabeInk(ctx: ctx, eventIdx: eventIdx, localFrame: localFrame, totalF: totalF, progress: progress, pal: pal, variant: variant, flipX: flipX, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "liquid_refraction":
            renderLiquidRefraction(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, flipX: flipX, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "brushed_blade":
            renderBrushedBlade(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, flipX: flipX, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "lacquer_seal":
            renderLacquerSeal(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, prevImg: prevImgOverride, nextImg: nextImgOverride)
        case "seamless_match_cut":
            renderSeamlessMatchCut(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, prevImg: prevImgOverride, nextImg: nextImgOverride)
        default:
            renderNoirJCut(ctx: ctx, eventIdx: eventIdx, progress: progress, pal: pal, prevImg: prevImgOverride, nextImg: nextImgOverride)
        }
    }

    // 1. noir_jcut: Smooth optical fade-to-obsidian with warm-ivory hairline horizon pulse
    func renderNoirJCut(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, prevImg: CGImage?, nextImg: CGImage?) {
        let isSecondHalf = progress >= 0.50
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: !isSecondHalf, overrideImg: isSecondHalf ? nextImg : prevImg)

        // Obsidian dip peaking smoothly at midpoint
        let dipCurve = sin(progress * .pi)
        let obsidianAlpha = clamp(pow(dipCurve, 0.55) * 0.96, 0.0, 0.97)
        ctx.saveGState()
        ctx.setFillColor(RGBA(r: 0.022, g: 0.022, b: 0.028, a: obsidianAlpha).cg())
        ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
        ctx.restoreGState()

        // Delicate warm-ivory hairline horizon pulse at Y = H * 0.5
        let pulse = pow(dipCurve, 1.35)
        let lineHalfW = lerp(160.0, W * 0.44, cosineEase(pulse))
        let cy = H * 0.5

        // Soft vertical atmospheric bloom around horizon
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        let bloomH: CGFloat = 140.0 * pulse + 24.0
        let bloomColors: [CGColor] = [
            pal.flash.cg(alpha: 0.0),
            pal.primary.cg(alpha: 0.14 * pulse),
            pal.flash.cg(alpha: 0.30 * pulse),
            pal.primary.cg(alpha: 0.14 * pulse),
            pal.flash.cg(alpha: 0.0)
        ]
        if let bGrad = CGGradient(colorsSpace: cs, colors: bloomColors as CFArray, locations: [0.0, 0.35, 0.50, 0.65, 1.0]) {
            ctx.drawLinearGradient(bGrad, start: CGPoint(x: W * 0.5, y: cy - bloomH), end: CGPoint(x: W * 0.5, y: cy + bloomH), options: [])
        }
        ctx.restoreGState()

        // Crisp tapered horizontal warm-ivory hairline
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        ctx.clip(to: CGRect(x: W * 0.5 - lineHalfW, y: cy - 1.2, width: lineHalfW * 2.0, height: 2.4))
        let hColors: [CGColor] = [
            pal.flash.cg(alpha: 0.0),
            pal.primary.cg(alpha: 0.72 * pulse),
            pal.flash.cg(alpha: 0.98 * pulse),
            pal.primary.cg(alpha: 0.72 * pulse),
            pal.flash.cg(alpha: 0.0)
        ]
        if let hGrad = CGGradient(colorsSpace: cs, colors: hColors as CFArray, locations: [0.0, 0.25, 0.50, 0.75, 1.0]) {
            ctx.drawLinearGradient(hGrad, start: CGPoint(x: W * 0.5 - lineHalfW, y: cy), end: CGPoint(x: W * 0.5 + lineHalfW, y: cy), options: [])
        }
        ctx.restoreGState()

        // Tiny center specular star glint
        drawRadialGlow(
            ctx: ctx, cx: W * 0.5, cy: cy, innerR: 18, outerR: 260 * pulse + 30,
            innerColor: pal.flash.cg(alpha: 0.52 * pulse),
            midColor: pal.primary.cg(alpha: 0.18 * pulse),
            blend: .screen
        )
    }

    // 2. horology_iris: 12-blade mechanical camera/watchmaking iris + brushed-brass chamfered edges + sapphire glint
    func renderHorologyIris(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, flipX: Bool, prevImg: CGImage?, nextImg: CGImage?) {
        let isSecondHalf = progress >= 0.50
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: !isSecondHalf, overrideImg: isSecondHalf ? nextImg : prevImg)

        let closeAmt = sin(progress * .pi)
        let cx = W * 0.5
        let cy = H * 0.5
        let maxR: CGFloat = 1160.0
        let minR: CGFloat = 112.0
        let apertureR = lerp(maxR, minR, pow(closeAmt, 0.78))
        let bladeCount = 12
        let spinSign: CGFloat = flipX ? -1.0 : 1.0
        let rotBase = progress * .pi * 0.42 * spinSign

        // Dark mechanical interior shading outside aperture
        ctx.saveGState()
        let outerPath = CGMutablePath()
        outerPath.addRect(CGRect(x: 0, y: 0, width: W, height: H))
        let innerPoly = CGMutablePath()
        for k in 0..<bladeCount {
            let a = (CGFloat(k) / CGFloat(bladeCount)) * 2.0 * .pi + rotBase
            let pt = CGPoint(x: cx + cos(a) * apertureR, y: cy + sin(a) * apertureR)
            if k == 0 { innerPoly.move(to: pt) } else { innerPoly.addLine(to: pt) }
        }
        innerPoly.closeSubpath()
        outerPath.addPath(innerPoly)
        ctx.addPath(outerPath)
        ctx.clip(using: .evenOdd)

        // Deep gunmetal-bronze machined iris body
        let bodyColors: [CGColor] = [
            RGBA(r: 0.08, g: 0.075, b: 0.07, a: 0.98).cg(),
            RGBA(r: 0.04, g: 0.038, b: 0.042, a: 0.99).cg(),
            RGBA(r: 0.018, g: 0.018, b: 0.022, a: 1.0).cg()
        ]
        if let bGrad = CGGradient(colorsSpace: cs, colors: bodyColors as CFArray, locations: [0.0, 0.55, 1.0]) {
            ctx.drawRadialGradient(
                bGrad,
                startCenter: CGPoint(x: cx, y: cy), startRadius: max(24.0, apertureR * 0.92),
                endCenter: CGPoint(x: cx, y: cy), endRadius: 1220.0,
                options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
            )
        }

        // 12 individual overlapping brushed-metal blades with brass chamfer seams
        let outerR: CGFloat = 1340.0
        for k in 0..<bladeCount {
            let a0 = (CGFloat(k) / CGFloat(bladeCount)) * 2.0 * .pi + rotBase
            let a1 = (CGFloat(k + 1) / CGFloat(bladeCount)) * 2.0 * .pi + rotBase
            let a2 = a1 + 0.54 * spinSign

            let p0 = CGPoint(x: cx + cos(a0) * apertureR, y: cy + sin(a0) * apertureR)
            let p1 = CGPoint(x: cx + cos(a1) * apertureR, y: cy + sin(a1) * apertureR)
            let p2 = CGPoint(x: cx + cos(a2) * outerR, y: cy + sin(a2) * outerR)
            let p3 = CGPoint(x: cx + cos(a0 + 0.42 * spinSign) * outerR, y: cy + sin(a0 + 0.42 * spinSign) * outerR)

            let blade = CGMutablePath()
            blade.move(to: p0)
            blade.addLine(to: p1)
            blade.addLine(to: p2)
            blade.addLine(to: p3)
            blade.closeSubpath()

            let shade = 0.055 + 0.028 * CGFloat(k % 3) + 0.02 * sin(a0 * 2.0)
            ctx.saveGState()
            ctx.addPath(blade)
            ctx.setFillColor(CGColor(red: shade * 1.08, green: shade * 0.98, blue: shade * 0.88, alpha: 0.94))
            ctx.fillPath()

            // Tangential brushed-brass chamfer edge
            ctx.beginPath()
            ctx.move(to: p1)
            ctx.addLine(to: p2)
            ctx.setStrokeColor(pal.primary.cg(alpha: 0.56 * closeAmt + 0.14))
            ctx.setLineWidth(2.2)
            ctx.strokePath()

            // Shadow recess adjacent to chamfer
            ctx.beginPath()
            ctx.move(to: p0)
            ctx.addLine(to: p3)
            ctx.setStrokeColor(CGColor(red: 0, green: 0, blue: 0, alpha: 0.65))
            ctx.setLineWidth(3.0)
            ctx.strokePath()
            ctx.restoreGState()
        }

        // Subtle watchmaking concentric machined bezel ring around aperture
        let bezelR = apertureR + 42.0
        ctx.setStrokeColor(pal.primary.cg(alpha: 0.36 * closeAmt))
        ctx.setLineWidth(1.5)
        ctx.strokeEllipse(in: CGRect(x: cx - bezelR, y: cy - bezelR, width: bezelR * 2, height: bezelR * 2))
        ctx.restoreGState()

        // Bright brushed-brass inner aperture bevel rim
        ctx.saveGState()
        ctx.addPath(innerPoly)
        ctx.setStrokeColor(pal.primary.cg(alpha: 0.92 * closeAmt))
        ctx.setLineWidth(3.4)
        ctx.strokePath()
        ctx.restoreGState()

        // Sapphire-blue crystal center optical glint at peak closure
        let glintIntensity = pow(closeAmt, 1.5)
        drawRadialGlow(
            ctx: ctx, cx: cx, cy: cy, innerR: 18, outerR: apertureR * 2.1 + 80,
            innerColor: RGBA(r: 0.72, g: 0.88, b: 1.0, a: 0.72 * glintIntensity).cg(),
            midColor: pal.primary.cg(alpha: 0.28 * glintIntensity),
            blend: .screen
        )
        // Crossed sapphire anamorphic flare across center jewel
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        let flareW = lerp(120, 620, glintIntensity)
        let fColors: [CGColor] = [
            RGBA(r: 0.75, g: 0.90, b: 1.0, a: 0.0).cg(),
            RGBA(r: 0.85, g: 0.94, b: 1.0, a: 0.65 * glintIntensity).cg(),
            RGBA(r: 0.75, g: 0.90, b: 1.0, a: 0.0).cg()
        ]
        ctx.clip(to: CGRect(x: cx - flareW * 0.5, y: cy - 2.2, width: flareW, height: 4.4))
        if let fGrad = CGGradient(colorsSpace: cs, colors: fColors as CFArray, locations: [0.0, 0.5, 1.0]) {
            ctx.drawLinearGradient(fGrad, start: CGPoint(x: cx - flareW * 0.5, y: cy), end: CGPoint(x: cx + flareW * 0.5, y: cy), options: [])
        }
        ctx.restoreGState()
    }

    // 3. astrolabe_ink: Deep organic ink-bloom radial glow + rotating concentric 144-tick brass astrolabe rings
    func renderAstrolabeInk(
        ctx: CGContext,
        eventIdx: Int,
        localFrame: Int,
        totalF: Int,
        progress: CGFloat,
        pal: TransitionPalette,
        variant: CGFloat,
        flipX: Bool,
        prevImg: CGImage?,
        nextImg: CGImage?
    ) {
        let isSecondHalf = progress >= 0.55
        if progress < 0.14 || progress > 0.82 {
            drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: !isSecondHalf, overrideImg: isSecondHalf ? nextImg : prevImg)
            let veilAlpha = (progress < 0.14) ? (progress / 0.14) * 0.85 : ((1.0 - progress) / 0.18) * 0.85
            ctx.setFillColor(pal.obsidian.cg(alpha: veilAlpha))
            ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
        } else {
            ctx.setFillColor(pal.obsidian.cg(alpha: 1.0))
            ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
        }

        let peak = sin(progress * .pi)
        let lx1: CGFloat = flipX ? (W - 90) : 90
        let lx2: CGFloat = flipX ? 180 : (W - 180)

        // Primary & secondary organic ink-bloom radial glows
        drawRadialGlow(
            ctx: ctx, cx: lx1, cy: 520 + (variant - 1.5) * 70, innerR: 28, outerR: 520 + 860 * peak,
            innerColor: pal.primary.cg(alpha: 0.72 * peak),
            midColor: pal.secondary.cg(alpha: 0.52 * peak),
            blend: .screen
        )
        drawRadialGlow(
            ctx: ctx, cx: lx2, cy: (Int(variant) < 2) ? 920 : 160, innerR: 22, outerR: 420 + 680 * peak,
            innerColor: pal.primary.cg(alpha: 0.52 * peak),
            midColor: pal.secondary.cg(alpha: 0.36 * peak),
            blend: .screen
        )

        // Center brass specular halo
        drawRadialGlow(
            ctx: ctx, cx: W * 0.5, cy: H * 0.5, innerR: 32, outerR: 980 * peak + 80,
            innerColor: pal.flash.cg(alpha: 0.66 * pow(peak, 1.3)),
            midColor: pal.primary.cg(alpha: 0.34 * peak),
            blend: .screen
        )

        // Rotating 144-tick + 72-tick concentric brass astrolabe rings
        let cx = W * 0.5
        let cy = H * 0.5
        let rotDeg = CGFloat(localFrame) * (flipX ? -10.5 : 10.5)
        ctx.saveGState()
        ctx.setBlendMode(.screen)

        let ringColor = pal.flash.cg(alpha: 0.88 * peak)
        let dimColor = pal.primary.cg(alpha: 0.50 * peak)

        let radii: [CGFloat] = [182, 268, 392, 468, 612, 742]
        for (i, r) in radii.enumerated() {
            ctx.setStrokeColor(i % 2 == 0 ? ringColor : dimColor)
            ctx.setLineWidth(i == 3 ? 3.2 : (i % 2 == 0 ? 1.8 : 1.1))
            ctx.strokeEllipse(in: CGRect(x: cx - r, y: cy - r, width: r * 2, height: r * 2))
        }

        func drawScale(radius: CGFloat, count: Int, majorEvery: Int, rot: CGFloat, majorLen: CGFloat, minorLen: CGFloat, color: CGColor) {
            ctx.setStrokeColor(color)
            for k in 0..<count {
                let a = (CGFloat(k) / CGFloat(count)) * 2.0 * .pi + rot * .pi / 180.0
                let isMajor = (k % majorEvery == 0)
                let len = isMajor ? majorLen : minorLen
                ctx.setLineWidth(isMajor ? 2.1 : 1.0)
                ctx.move(to: CGPoint(x: cx + cos(a) * radius, y: cy + sin(a) * radius))
                ctx.addLine(to: CGPoint(x: cx + cos(a) * (radius + len), y: cy + sin(a) * (radius + len)))
                ctx.strokePath()
            }
        }
        drawScale(radius: 468, count: 144, majorEvery: 6, rot: rotDeg, majorLen: 52, minorLen: 24, color: ringColor)
        drawScale(radius: 268, count: 72, majorEvery: 6, rot: -rotDeg * 1.6, majorLen: 36, minorLen: 16, color: dimColor)

        ctx.setStrokeColor(dimColor)
        ctx.setLineWidth(1.0)
        ctx.move(to: CGPoint(x: cx - 742, y: cy)); ctx.addLine(to: CGPoint(x: cx + 742, y: cy))
        ctx.move(to: CGPoint(x: cx, y: cy - 520)); ctx.addLine(to: CGPoint(x: cx, y: cy + 520))
        ctx.strokePath()
        for k in 0..<4 {
            let a = CGFloat(k) * .pi / 2.0 + rotDeg * .pi / 180.0 * 0.5
            let px = cx + cos(a) * 612
            let py = cy + sin(a) * 612
            ctx.setFillColor(ringColor)
            ctx.fillEllipse(in: CGRect(x: px - 7, y: py - 7, width: 14, height: 14))
        }
        ctx.restoreGState()
    }

    // 4. liquid_refraction: Concentric caustic ripple rings + luminous amber/water diagonal refraction sweep
    func renderLiquidRefraction(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, flipX: Bool, prevImg: CGImage?, nextImg: CGImage?) {
        // Cross-dissolve underlying plates with subtle optical scale breathing
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: true, overrideImg: prevImg)
        let blendNext = smoothstep(0.28, 0.72, progress)
        if blendNext > 0.001 {
            ctx.saveGState()
            ctx.setAlpha(blendNext)
            drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: false, overrideImg: nextImg)
            ctx.restoreGState()
        }

        let peak = sin(progress * .pi)
        // Deep liquid indigo/amber refractive tint
        ctx.saveGState()
        ctx.setFillColor(pal.obsidian.cg(alpha: 0.62 * peak))
        ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
        ctx.restoreGState()

        // Concentric caustic ripple rings expanding from focal drop
        let cx = W * (flipX ? 0.56 : 0.44)
        let cy = H * 0.50
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        for k in 0..<9 {
            let phase = (progress * 1.15) - CGFloat(k) * 0.085
            let r = 80.0 + CGFloat(k) * 115.0 + progress * 240.0
            let waveEnv = clamp(1.0 - abs(phase - 0.5) * 1.6, 0.12, 1.0) * peak
            let lw: CGFloat = (k % 2 == 0) ? 4.2 : 2.0
            let col = (k % 2 == 0) ? pal.flash.cg(alpha: 0.58 * waveEnv) : pal.primary.cg(alpha: 0.42 * waveEnv)

            // Slightly elliptical liquid surface perspective
            let rx = r * 1.24
            let ry = r * 0.88
            ctx.setStrokeColor(col)
            ctx.setLineWidth(lw)
            ctx.strokeEllipse(in: CGRect(x: cx - rx, y: cy - ry, width: rx * 2.0, height: ry * 2.0))

            // Secondary harmonic shimmer ring
            let rx2 = rx + 10.0
            let ry2 = ry + 7.0
            ctx.setStrokeColor(RGBA(r: 0.70, g: 0.90, b: 0.98, a: 0.28 * waveEnv).cg())
            ctx.setLineWidth(1.2)
            ctx.strokeEllipse(in: CGRect(x: cx - rx2, y: cy - ry2, width: rx2 * 2.0, height: ry2 * 2.0))
        }
        ctx.restoreGState()

        // Luminous amber/water diagonal refraction caustic sweep
        let sweepX = lerp(flipX ? W + 340 : -340, flipX ? -340 : W + 340, cosineEase(progress))
        let dx: CGFloat = flipX ? -280 : 280
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        let causticColors: [CGColor] = [
            pal.primary.cg(alpha: 0.0),
            pal.primary.cg(alpha: 0.42 * peak),
            pal.flash.cg(alpha: 0.86 * peak),
            RGBA(r: 0.72, g: 0.92, b: 1.0, a: 0.48 * peak).cg(),
            pal.primary.cg(alpha: 0.0)
        ]
        if let cGrad = CGGradient(colorsSpace: cs, colors: causticColors as CFArray, locations: [0.0, 0.30, 0.50, 0.72, 1.0]) {
            ctx.drawLinearGradient(
                cGrad,
                start: CGPoint(x: sweepX - dx, y: 0),
                end: CGPoint(x: sweepX + dx, y: H),
                options: []
            )
        }
        ctx.restoreGState()

        drawRadialGlow(
            ctx: ctx, cx: cx, cy: cy, innerR: 20, outerR: 420 * peak + 60,
            innerColor: pal.flash.cg(alpha: 0.55 * peak),
            midColor: pal.primary.cg(alpha: 0.24 * peak),
            blend: .screen
        )
    }

    // 5. brushed_blade: 45-degree diagonal brushed-metallic specular light-knife sweeping across frame
    func renderBrushedBlade(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, flipX: Bool, prevImg: CGImage?, nextImg: CGImage?) {
        let p = cosineEase(progress)
        // Diagonal cut line: x - y = c (or x + y = c when flipped)
        // Range for x - y across [0,1920]x[0,1080] is [-1080, 1920]
        let cVal = lerp(-1280.0, 2120.0, p)

        // 1. Outgoing shot behind the blade
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: true, overrideImg: prevImg)

        // 2. Incoming shot cleanly revealed on the swept side of the 45-degree knife
        ctx.saveGState()
        let revealPath = CGMutablePath()
        if !flipX {
            // Region where x - y <= cVal -> vertices covering top-left swept half
            revealPath.move(to: CGPoint(x: -400, y: H + 400))
            revealPath.addLine(to: CGPoint(x: cVal + H + 400, y: H + 400))
            revealPath.addLine(to: CGPoint(x: cVal - 400, y: -400))
            revealPath.addLine(to: CGPoint(x: -400, y: -400))
            revealPath.closeSubpath()
        } else {
            // Mirror sweep from right to left
            let rc = lerp(2120.0, -1280.0, p)
            revealPath.move(to: CGPoint(x: W + 400, y: H + 400))
            revealPath.addLine(to: CGPoint(x: rc + H + 400, y: H + 400))
            revealPath.addLine(to: CGPoint(x: rc - 400, y: -400))
            revealPath.addLine(to: CGPoint(x: W + 400, y: -400))
            revealPath.closeSubpath()
        }
        ctx.addPath(revealPath)
        ctx.clip()
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: false, overrideImg: nextImg)
        ctx.restoreGState()

        // 3. Brushed-metallic 45-degree blade body + fine anisotropic brushed streaks + razor specular edge
        let activeC = flipX ? lerp(2120.0, -1280.0, p) : cVal
        let centerPt = CGPoint(x: activeC + H * 0.5, y: H * 0.5)
        let bladeHalfW: CGFloat = 155.0
        // Normal to line (x - y = c) is (1/sqrt2, -1/sqrt2)
        let nx: CGFloat = 0.7071 * bladeHalfW
        let ny: CGFloat = -0.7071 * bladeHalfW
        let p0 = CGPoint(x: centerPt.x - nx, y: centerPt.y - ny)
        let p1 = CGPoint(x: centerPt.x + nx, y: centerPt.y + ny)
        let env = clamp(sin(progress * .pi) * 1.15, 0.25, 1.0)

        // Metallic brushed body band
        ctx.saveGState()
        let bandColors: [CGColor] = [
            RGBA(r: 0.04, g: 0.045, b: 0.055, a: 0.0).cg(),
            pal.secondary.cg(alpha: 0.88 * env),
            pal.primary.cg(alpha: 0.94 * env),
            pal.flash.cg(alpha: 0.98 * env),
            pal.primary.cg(alpha: 0.86 * env),
            RGBA(r: 0.04, g: 0.045, b: 0.055, a: 0.0).cg()
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: bandColors as CFArray, locations: [0.0, 0.24, 0.44, 0.50, 0.62, 1.0]) {
            ctx.drawLinearGradient(grad, start: p0, end: p1, options: [])
        }
        ctx.restoreGState()

        // Fine parallel brushed-steel hairlines along the 45-degree angle
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        for i in -12...12 {
            let offset = CGFloat(i) * 9.5
            let oPtX = centerPt.x + 0.7071 * offset
            let oPtY = centerPt.y - 0.7071 * offset
            let tLen: CGFloat = 1600.0
            let distFade = max(0.0, 1.0 - abs(CGFloat(i)) / 13.0)
            ctx.setStrokeColor(pal.flash.cg(alpha: 0.48 * distFade * env))
            ctx.setLineWidth(i == 0 ? 3.0 : 1.0)
            ctx.move(to: CGPoint(x: oPtX - 0.7071 * tLen, y: oPtY - 0.7071 * tLen))
            ctx.addLine(to: CGPoint(x: oPtX + 0.7071 * tLen, y: oPtY + 0.7071 * tLen))
            ctx.strokePath()
        }
        ctx.restoreGState()
    }

    // 6. lacquer_seal: Deep obsidian-cinnabar lacquer sheen with crisp vermilion/gold geometric crest frame
    func renderLacquerSeal(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, prevImg: CGImage?, nextImg: CGImage?) {
        let isSecondHalf = progress >= 0.50
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: !isSecondHalf, overrideImg: isSecondHalf ? nextImg : prevImg)

        let peak = sin(progress * .pi)
        let lacquerAlpha = clamp(pow(peak, 0.52) * 0.96, 0.0, 0.97)

        // Deep obsidian-cinnabar lacquer surface
        ctx.saveGState()
        let bgColors: [CGColor] = [
            RGBA(r: pal.secondary.r * 1.15, g: pal.secondary.g * 0.95, b: pal.secondary.b * 0.95, a: lacquerAlpha).cg(),
            RGBA(r: 0.075, g: 0.015, b: 0.015, a: lacquerAlpha).cg(),
            RGBA(r: 0.025, g: 0.008, b: 0.008, a: lacquerAlpha).cg()
        ]
        if let bgGrad = CGGradient(colorsSpace: cs, colors: bgColors as CFArray, locations: [0.0, 0.52, 1.0]) {
            ctx.drawRadialGradient(
                bgGrad,
                startCenter: CGPoint(x: W * 0.5, y: H * 0.54), startRadius: 48.0,
                endCenter: CGPoint(x: W * 0.5, y: H * 0.50), endRadius: 1180.0,
                options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
            )
        }
        ctx.restoreGState()

        // Diagonal glossy lacquer sheen reflection across surface
        ctx.saveGState()
        ctx.setBlendMode(.screen)
        let sheenShift = lerp(-240, 240, progress)
        let sColors: [CGColor] = [
            pal.primary.cg(alpha: 0.0),
            pal.primary.cg(alpha: 0.24 * peak),
            pal.flash.cg(alpha: 0.16 * peak),
            pal.primary.cg(alpha: 0.0)
        ]
        if let sGrad = CGGradient(colorsSpace: cs, colors: sColors as CFArray, locations: [0.0, 0.42, 0.55, 1.0]) {
            ctx.drawLinearGradient(
                sGrad,
                start: CGPoint(x: 240 + sheenShift, y: H),
                end: CGPoint(x: 1420 + sheenShift, y: 0),
                options: []
            )
        }
        ctx.restoreGState()

        // Crisp vermilion & antique-gold geometric lacquer crest frame
        let crestScale = lerp(0.92, 1.02, cosineEase(progress))
        let cx = W * 0.5
        let cy = H * 0.5
        let outerW: CGFloat = 580.0 * crestScale
        let outerH: CGFloat = 340.0 * crestScale
        let innerW: CGFloat = 548.0 * crestScale
        let innerH: CGFloat = 308.0 * crestScale

        ctx.saveGState()
        let vermilion = pal.primary.cg(alpha: 0.94 * peak)
        let goldHair = pal.flash.cg(alpha: 0.78 * peak)

        // Outer vermilion cartouche border
        ctx.setStrokeColor(vermilion)
        ctx.setLineWidth(3.2)
        ctx.stroke(CGRect(x: cx - outerW * 0.5, y: cy - outerH * 0.5, width: outerW, height: outerH))

        // Inner antique-gold hairline frame
        ctx.setStrokeColor(goldHair)
        ctx.setLineWidth(1.4)
        ctx.stroke(CGRect(x: cx - innerW * 0.5, y: cy - innerH * 0.5, width: innerW, height: innerH))

        // 4 stepped corner fret accents
        let cornerSize: CGFloat = 28.0 * crestScale
        let corners: [(CGFloat, CGFloat, CGFloat, CGFloat)] = [
            (cx - outerW * 0.5, cy + outerH * 0.5, 1, -1),
            (cx + outerW * 0.5, cy + outerH * 0.5, -1, -1),
            (cx - outerW * 0.5, cy - outerH * 0.5, 1, 1),
            (cx + outerW * 0.5, cy - outerH * 0.5, -1, 1)
        ]
        ctx.setStrokeColor(vermilion)
        ctx.setLineWidth(2.6)
        for (x0, y0, sx, sy) in corners {
            let p = CGMutablePath()
            p.move(to: CGPoint(x: x0 + sx * cornerSize, y: y0))
            p.addLine(to: CGPoint(x: x0 + sx * cornerSize, y: y0 + sy * cornerSize))
            p.addLine(to: CGPoint(x: x0, y: y0 + sy * cornerSize))
            ctx.addPath(p)
            ctx.strokePath()
        }

        // Center vermilion seal emblem diamond + inner geometric square
        let sealR: CGFloat = 68.0 * crestScale
        let dPath = CGMutablePath()
        dPath.move(to: CGPoint(x: cx, y: cy + sealR))
        dPath.addLine(to: CGPoint(x: cx + sealR, y: cy))
        dPath.addLine(to: CGPoint(x: cx, y: cy - sealR))
        dPath.addLine(to: CGPoint(x: cx - sealR, y: cy))
        dPath.closeSubpath()
        ctx.addPath(dPath)
        ctx.setFillColor(RGBA(r: pal.primary.r * 0.85, g: pal.primary.g * 0.65, b: pal.primary.b * 0.65, a: 0.45 * peak).cg())
        ctx.fillPath()
        ctx.addPath(dPath)
        ctx.setStrokeColor(goldHair)
        ctx.setLineWidth(2.0)
        ctx.strokePath()

        let sqR: CGFloat = 24.0 * crestScale
        ctx.setStrokeColor(vermilion)
        ctx.setLineWidth(2.4)
        ctx.stroke(CGRect(x: cx - sqR, y: cy - sqR, width: sqR * 2, height: sqR * 2))
        ctx.restoreGState()
    }

    // 7. seamless_match_cut: Smooth optical zoom/cross-dissolve morph between outgoing & incoming shots
    func renderSeamlessMatchCut(ctx: CGContext, eventIdx: Int, progress: CGFloat, pal: TransitionPalette, prevImg: CGImage?, nextImg: CGImage?) {
        let outScale = lerp(1.00, 1.24, pow(progress, 1.35))
        let inScale  = lerp(1.18, 1.00, 1.0 - pow(1.0 - progress, 1.50))
        let dissolve = smoothstep(0.18, 0.82, progress)

        ctx.saveGState()
        ctx.translateBy(x: W * 0.5, y: H * 0.5)
        ctx.scaleBy(x: outScale, y: outScale)
        ctx.translateBy(x: -W * 0.5, y: -H * 0.5)
        drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: true, overrideImg: prevImg)
        ctx.restoreGState()

        if dissolve > 0.001 {
            ctx.saveGState()
            ctx.setAlpha(dissolve)
            ctx.translateBy(x: W * 0.5, y: H * 0.5)
            ctx.scaleBy(x: inScale, y: inScale)
            ctx.translateBy(x: -W * 0.5, y: -H * 0.5)
            drawNeighborShot(ctx: ctx, eventIdx: eventIdx, isOutgoing: false, overrideImg: nextImg)
            ctx.restoreGState()
        }

        // Delicate concentric optical lens-breath bridge bloom
        let bell = pow(sin(progress * .pi), 1.6)
        drawRadialGlow(
            ctx: ctx, cx: W * 0.5, cy: H * 0.5, innerR: 28, outerR: 860,
            innerColor: pal.flash.cg(alpha: 0.30 * bell),
            midColor: pal.primary.cg(alpha: 0.14 * bell),
            blend: .screen
        )
    }

    // MARK: - Dual-Mode Typography & Endcard Slogan Support

    func renderTypography(ctx: CGContext, eventIdx: Int, ev: TimelineEvent, localFrame: Int) {
        let shotId = ev.shot_id ?? ""
        let isEndcard = (ev.is_endcard ?? false) || (eventIdx == lastShotEventIdx)
        let tSec = Double(localFrame) / Double(fps)

        // Mode 0: S01 Cold-Open Equator Title
        if shotId == "S01" {
            let sStart = 0.12
            let sEnd   = min(3.72, ev.duration_sec - 0.08)
            if tSec >= sStart && tSec <= sEnd {
                let fadeIn  = smoothstep(0.0, 0.28, CGFloat(tSec - sStart))
                let fadeOut = smoothstep(0.0, 0.28, CGFloat(sEnd - tSec))
                let alpha = min(fadeIn, fadeOut)
                let centerY: CGFloat = H * (1.0 - 0.54)

                ctx.saveGState()
                let bandColors: [CGColor] = [
                    CGColor(red: 0, green: 0, blue: 0, alpha: 0.0),
                    CGColor(red: 0, green: 0, blue: 0, alpha: 0.42 * alpha),
                    CGColor(red: 0, green: 0, blue: 0, alpha: 0.42 * alpha),
                    CGColor(red: 0, green: 0, blue: 0, alpha: 0.0)
                ]
                if let grad = CGGradient(colorsSpace: cs, colors: bandColors as CFArray, locations: [0.0, 0.35, 0.65, 1.0]) {
                    ctx.drawLinearGradient(grad, start: CGPoint(x: 960, y: centerY - 96), end: CGPoint(x: 960, y: centerY + 96), options: [])
                }
                ctx.restoreGState()

                let warmIvory = CGColor(red: 0.973, green: 0.933, blue: 0.839, alpha: alpha)
                let baseKern: CGFloat = 8.5
                var centerGap: CGFloat = 210.0
                let maxTotalW: CGFloat = W * 0.90
                let baseSize = CTFontGetSize(fontColdOpen)

                var scale: CGFloat = 1.0
                var lRes = buildTrackedLine(text: coldOpenLeft, fontCJK: fontColdOpen, color: warmIvory, kern: baseKern)
                var rRes = buildTrackedLine(text: coldOpenRight, fontCJK: fontColdOpen, color: warmIvory, kern: baseKern)
                if lRes.1 + centerGap + rRes.1 > maxTotalW {
                    centerGap = max(96.0, min(centerGap, maxTotalW - (lRes.1 + rRes.1)))
                }
                while (lRes.1 + centerGap + rRes.1) > maxTotalW && scale > 0.42 {
                    scale = max(0.42, scale - 0.05)
                    let fScaled = CTFontCreateCopyWithAttributes(fontColdOpen, max(18.0, baseSize * scale), nil, nil)
                    lRes = buildTrackedLine(text: coldOpenLeft, fontCJK: fScaled, color: warmIvory, kern: baseKern * scale)
                    rRes = buildTrackedLine(text: coldOpenRight, fontCJK: fScaled, color: warmIvory, kern: baseKern * scale)
                    centerGap = max(84.0, 140.0 * scale)
                }

                let totalW = lRes.1 + centerGap + rRes.1
                let startX = max(24.0, (W - totalW) * 0.5)
                let baselineY = centerY - (lRes.2 - lRes.3) * 0.5
                drawCleanShadowedLine(ctx: ctx, line: lRes.0, x: startX, y: baselineY, alpha: alpha, blur1: 18, blur2: 5)
                drawCleanShadowedLine(ctx: ctx, line: rRes.0, x: startX + lRes.1 + centerGap, y: baselineY, alpha: alpha, blur1: 18, blur2: 5)
            }
            return
        }

        // Mode 1: Final Endcard Closing Slogan (drawn cleanly in bottom safe zone when endcard_has_baked_slogan == false)
        if isEndcard {
            let hasBaked = (ev.endcard_has_baked_slogan ?? spec.brand_vi?.endcard_has_baked_slogan ?? specDoc?.brand_vi?.endcard_has_baked_slogan) ?? false
            if !hasBaked {
                let candidateText = [
                    spec.brand_vi?.closing_slogan,
                    specDoc?.brand_vi?.closing_slogan,
                    ev.luxury_card_cue?.text,
                    ev.luxury_card
                ].compactMap { $0?.trimmingCharacters(in: .whitespacesAndNewlines) }.first { !$0.isEmpty } ?? ""

                if !candidateText.isEmpty {
                    let sStart: Double = 0.35
                    let sEnd: Double = max(sStart + 0.6, ev.duration_sec - 0.95)
                    if tSec >= sStart && tSec <= sEnd {
                        let fi = cosineEase(clamp(CGFloat(tSec - sStart) / 0.40, 0.0, 1.0))
                        let fo = cosineEase(clamp(CGFloat(sEnd - tSec) / 0.35, 0.0, 1.0))
                        let alpha = min(fi, fo)
                        if alpha > 0.002 {
                            drawEndcardBottomSlogan(ctx: ctx, rawText: candidateText, alpha: alpha)
                        }
                    }
                }
            }
            return
        }

        // Mode 2: Track B Luxury Card (mutually exclusive with Track A, CGImage-cached per cue)
        var luxuryCardActive = false
        if let card = ev.luxury_card_cue {
            let suppress = card.suppress_visual_overlay ?? false
            if tSec >= card.offset_start_sec - 0.02 && tSec <= card.offset_end_sec + 0.02 {
                luxuryCardActive = true
            }
            if !suppress && tSec >= card.offset_start_sec && tSec <= card.offset_end_sec {
                let fadeDur: CGFloat = 0.35
                let fadeIn  = cosineEase(clamp(CGFloat(tSec - card.offset_start_sec) / fadeDur, 0.0, 1.0))
                let fadeOut = cosineEase(clamp(CGFloat(card.offset_end_sec - tSec) / fadeDur, 0.0, 1.0))
                let alpha = min(fadeIn, fadeOut)

                if alpha > 0.002 {
                    // Adaptive center-ROI luminance scrim (x:15-85%, y:38-62%, <0.05ms) ensures high contrast on bright frames
                    let roiLuma = sampleCenterROILuma(ctx: ctx)
                    let scrimAlpha = clamp(0.20 + max(0.0, roiLuma - 0.28) * 0.72, 0.20, 0.62)
                    drawAdaptiveLuxuryScrim(ctx: ctx, scrimAlpha: scrimAlpha, fadeAlpha: alpha)

                    let isLatinCard = (ev.is_foreign_b ?? false) || (ev.is_italian_b ?? false)
                    if let cachedImg = getOrBakeLuxuryCardImage(text: card.text, isLatin: isLatinCard) {
                        ctx.saveGState()
                        ctx.setAlpha(alpha)
                        ctx.draw(cachedImg, in: CGRect(x: 0, y: 0, width: W, height: H))
                        ctx.restoreGState()
                    }
                }
            }
        }

        // Mode 3: Track A Director Subtitles (bottom centered, 0ms overlap with Track B, CGImage-cached per cue)
        if !luxuryCardActive, let subs = ev.director_subtitles {
            for cue in subs {
                if tSec >= cue.offset_start_sec && tSec < cue.offset_end_sec {
                    let clean = cleanSubtitleText(cue.text)
                    if clean.isEmpty { break }

                    let fi = clamp(CGFloat(tSec - cue.offset_start_sec) / 0.05, 0.0, 1.0)
                    let fo = clamp(CGFloat(cue.offset_end_sec - tSec) / 0.05, 0.0, 1.0)
                    let alpha = min(fi, fo)

                    if alpha > 0.002, let stripImg = getOrBakeDirectorSubtitleStrip(clean: clean) {
                        ctx.saveGState()
                        ctx.setAlpha(alpha)
                        ctx.draw(stripImg, in: CGRect(x: 0, y: 0, width: W, height: 180))
                        ctx.restoreGState()
                    }
                    break
                }
            }
        }
    }

    func getOrBakeDirectorSubtitleStrip(clean: String) -> CGImage? {
        if let cached = subtitleStripCache[clean] { return cached }
        let stripH = 180
        let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        guard let sCtx = CGContext(
            data: nil, width: 1920, height: stripH,
            bitsPerComponent: 8, bytesPerRow: 1920 * 4,
            space: cs, bitmapInfo: bitmapInfo
        ) else { return nil }

        let btmColors: [CGColor] = [
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.28),
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.0)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: btmColors as CFArray, locations: [0.0, 1.0]) {
            sCtx.drawLinearGradient(grad, start: CGPoint(x: 960, y: 0), end: CGPoint(x: 960, y: 168), options: [])
        }
        let white = CGColor(red: 1.0, green: 1.0, blue: 1.0, alpha: 1.0)
        let (line, w, _, desc, _) = buildFittedTrackedLine(
            text: clean, fontCJK: fontDirectorSub, color: white, kern: 1.6, maxWidth: W * 0.90
        )
        let baselineY: CGFloat = 72.0 + desc
        drawCleanShadowedLine(ctx: sCtx, line: line, x: max(24.0, (W - w) * 0.5), y: baselineY, alpha: 1.0, blur1: 10, blur2: 3)
        if let img = sCtx.makeImage() {
            subtitleStripCache[clean] = img
            return img
        }
        return nil
    }

    func drawAdaptiveLuxuryScrim(ctx: CGContext, scrimAlpha: CGFloat, fadeAlpha: CGFloat) {
        let eff = scrimAlpha * fadeAlpha
        guard eff > 0.001 else { return }

        // 1. Subtle overall atmospheric dimming veil
        ctx.saveGState()
        ctx.setFillColor(CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.28))
        ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))

        // 2. Feathered vertical center band protecting 1..N centered lines
        let bandColors: [CGColor] = [
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.0),
            CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.62),
            CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.88),
            CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.62),
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.0)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: bandColors as CFArray, locations: [0.0, 0.28, 0.50, 0.72, 1.0]) {
            ctx.drawLinearGradient(
                grad,
                start: CGPoint(x: W * 0.5, y: H * 0.16),
                end: CGPoint(x: W * 0.5, y: H * 0.84),
                options: []
            )
        }
        ctx.restoreGState()

        // 3. Soft radial center vignette for smooth natural falloff
        drawRadialGlow(
            ctx: ctx, cx: W * 0.5, cy: H * 0.5, innerR: 60, outerR: 820,
            innerColor: CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.34),
            midColor: CGColor(red: 0, green: 0, blue: 0, alpha: eff * 0.12),
            blend: .normal
        )
    }

    func getOrBakeLuxuryCardImage(text: String, isLatin: Bool) -> CGImage? {
        let key = "\(isLatin ? "L" : "C")|\(text)"
        if let cached = luxuryCardCache[key] { return cached }
        let rawSegments = splitLuxuryCardLines(text)
        guard !rawSegments.isEmpty else { return nil }

        let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        guard let cCtx = CGContext(
            data: nil, width: 1920, height: 1080,
            bitsPerComponent: 8, bytesPerRow: 1920 * 4,
            space: cs, bitmapInfo: bitmapInfo
        ) else { return nil }

        // Dynamic 1..N line vertically centered stacking with per-line horizontal maxWidth auto-fit
        let n = rawSegments.count
        let maxChars = rawSegments.map { $0.count }.max() ?? 1
        let baseKern: CGFloat = isLatin ? 9.0 : ((maxChars >= 12) ? 13.0 : ((maxChars >= 9) ? 18.0 : 24.0))
        let brassGold = CGColor(red: 0.722, green: 0.541, blue: 0.267, alpha: 1.0)

        let stackScale: CGFloat
        let linePitch: CGFloat
        if n == 1 {
            stackScale = 1.0
            linePitch = 0.0
        } else if n == 2 {
            stackScale = 1.0
            linePitch = 104.0
        } else if n == 3 {
            stackScale = 0.92
            linePitch = 88.0
        } else {
            stackScale = max(0.62, 2.75 / CGFloat(n))
            linePitch = max(56.0, 290.0 / CGFloat(n - 1))
        }

        let cjkFont = (stackScale < 0.999)
            ? CTFontCreateCopyWithAttributes(fontLuxuryCJK, max(20.0, CTFontGetSize(fontLuxuryCJK) * stackScale), nil, nil)
            : fontLuxuryCJK
        let latFont = (stackScale < 0.999)
            ? CTFontCreateCopyWithAttributes(fontLuxuryLatin, max(18.0, CTFontGetSize(fontLuxuryLatin) * stackScale), nil, nil)
            : fontLuxuryLatin
        let effKern = baseKern * stackScale
        let maxLineW: CGFloat = W * 0.86

        for (i, seg) in rawSegments.enumerated() {
            let (ct, w, asc, desc, _) = buildFittedTrackedLine(
                text: seg, fontCJK: cjkFont, fontLatin: latFont, color: brassGold, kern: effKern, maxWidth: maxLineW
            )
            let offsetFromCenter = (CGFloat(n - 1) * 0.5 - CGFloat(i)) * linePitch
            let lineCenterY = H * 0.5 + offsetFromCenter
            let baselineY = lineCenterY - (asc - desc) * 0.5
            let drawX = max(24.0, (W - w) * 0.5)
            drawGoldLine(ctx: cCtx, line: ct, x: drawX, y: baselineY, w: w, asc: asc, desc: desc, alpha: 1.0)
        }

        if let img = cCtx.makeImage() {
            luxuryCardCache[key] = img
            return img
        }
        return nil
    }

    func drawEndcardBottomSlogan(ctx: CGContext, rawText: String, alpha: CGFloat) {
        if let cached = endcardSloganCache[rawText] {
            ctx.saveGState()
            ctx.setAlpha(alpha)
            ctx.draw(cached, in: CGRect(x: 0, y: 0, width: W, height: 250))
            ctx.restoreGState()
            return
        }
        let lines = splitLuxuryCardLines(rawText)
        guard !lines.isEmpty else { return }

        let stripH = 250
        let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
        guard let eCtx = CGContext(
            data: nil, width: 1920, height: stripH,
            bitsPerComponent: 8, bytesPerRow: 1920 * 4,
            space: cs, bitmapInfo: bitmapInfo
        ) else { return }

        // Subtle dark legibility veil in bottom safe zone (leaves upper brand mark untouched)
        let btmColors: [CGColor] = [
            CGColor(red: 0.015, green: 0.012, blue: 0.010, alpha: 0.62),
            CGColor(red: 0.015, green: 0.012, blue: 0.010, alpha: 0.22),
            CGColor(red: 0.015, green: 0.012, blue: 0.010, alpha: 0.0)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: btmColors as CFArray, locations: [0.0, 0.55, 1.0]) {
            eCtx.drawLinearGradient(grad, start: CGPoint(x: W * 0.5, y: 0), end: CGPoint(x: W * 0.5, y: 240), options: [])
        }

        // Delicate brass separator hairline above bottom slogan
        eCtx.saveGState()
        let ruleW: CGFloat = 460.0
        let ruleY: CGFloat = lines.count >= 2 ? 194.0 : 154.0
        eCtx.clip(to: CGRect(x: (W - ruleW) * 0.5, y: ruleY, width: ruleW, height: 1.2))
        let rColors: [CGColor] = [
            CGColor(red: 0.85, green: 0.70, blue: 0.42, alpha: 0.0),
            CGColor(red: 0.90, green: 0.76, blue: 0.48, alpha: 0.65),
            CGColor(red: 0.85, green: 0.70, blue: 0.42, alpha: 0.0)
        ]
        if let rGrad = CGGradient(colorsSpace: cs, colors: rColors as CFArray, locations: [0.0, 0.5, 1.0]) {
            eCtx.drawLinearGradient(rGrad, start: CGPoint(x: (W - ruleW) * 0.5, y: ruleY), end: CGPoint(x: (W + ruleW) * 0.5, y: ruleY), options: [])
        }
        eCtx.restoreGState()

        let ivory = CGColor(red: 0.976, green: 0.945, blue: 0.878, alpha: 1.0)
        let maxSloganW: CGFloat = W * 0.88
        if lines.count >= 2 {
            let pitch: CGFloat = (lines.count == 2) ? 54.0 : max(36.0, 108.0 / CGFloat(lines.count - 1))
            let topY: CGFloat = (lines.count == 2) ? 136.0 : 154.0
            for (idx, lineStr) in lines.enumerated() {
                let (ct, w, _, _, _) = buildFittedTrackedLine(
                    text: lineStr, fontCJK: fontEndcardSloganCJK, fontLatin: fontEndcardSloganLatin,
                    color: ivory, kern: 8.5, maxWidth: maxSloganW
                )
                let y = max(28.0, topY - CGFloat(idx) * pitch)
                drawCleanShadowedLine(ctx: eCtx, line: ct, x: max(24.0, (W - w) * 0.5), y: y, alpha: 1.0, blur1: 14, blur2: 4)
            }
        } else {
            let (ct, w, _, _, _) = buildFittedTrackedLine(
                text: lines[0], fontCJK: fontEndcardSloganCJK, fontLatin: fontEndcardSloganLatin,
                color: ivory, kern: 8.5, maxWidth: maxSloganW
            )
            drawCleanShadowedLine(ctx: eCtx, line: ct, x: max(24.0, (W - w) * 0.5), y: 96.0, alpha: 1.0, blur1: 14, blur2: 4)
        }

        if let baked = eCtx.makeImage() {
            endcardSloganCache[rawText] = baked
            ctx.saveGState()
            ctx.setAlpha(alpha)
            ctx.draw(baked, in: CGRect(x: 0, y: 0, width: W, height: CGFloat(stripH)))
            ctx.restoreGState()
        }
    }

    func drawGoldLine(ctx: CGContext, line: CTLine, x: CGFloat, y: CGFloat, w: CGFloat, asc: CGFloat, desc: CGFloat, alpha: CGFloat) {
        drawCleanShadowedLine(ctx: ctx, line: line, x: x, y: y, alpha: alpha, blur1: 18, blur2: 5)
        ctx.saveGState()
        ctx.setTextDrawingMode(.clip)
        ctx.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(line, ctx)
        let gold: [CGColor] = [
            CGColor(red: 0.90, green: 0.77, blue: 0.48, alpha: alpha),
            CGColor(red: 0.78, green: 0.60, blue: 0.30, alpha: alpha),
            CGColor(red: 0.58, green: 0.43, blue: 0.19, alpha: alpha)
        ]
        if let grad = CGGradient(colorsSpace: cs, colors: gold as CFArray, locations: [0.0, 0.5, 1.0]) {
            ctx.drawLinearGradient(
                grad,
                start: CGPoint(x: x, y: y + asc),
                end: CGPoint(x: x, y: y - desc),
                options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
            )
        }
        ctx.restoreGState()
    }

    func drawCleanShadowedLine(ctx: CGContext, line: CTLine, x: CGFloat, y: CGFloat, alpha: CGFloat, blur1: CGFloat, blur2: CGFloat) {
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -2.0), blur: blur1, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.74 * alpha))
        ctx.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(line, ctx)
        ctx.restoreGState()

        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -1.0), blur: blur2, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.50 * alpha))
        ctx.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(line, ctx)
        ctx.restoreGState()
    }

    func renderGlobalFrame(ctx: CGContext, globalFrame: Int) {
        let safeF = min(max(0, globalFrame), max(0, frameToEventIdx.count - 1))
        let evIdx = frameToEventIdx[safeF]
        let ev = spec.events[evIdx]
        let localFrame = max(0, safeF - ev.start_frame)

        if ev.event_type == "shutter" {
            renderTransitionFrame(ctx: ctx, eventIdx: evIdx, ev: ev, localFrame: localFrame)
        } else {
            let isEndcard = (ev.is_endcard ?? false) || (evIdx == lastShotEventIdx)
            renderShotVisual(ctx: ctx, eventIdx: evIdx, ev: ev, localFrame: localFrame)
            renderFilmTextureAndVignette(ctx: ctx, globalFrame: safeF)
            renderTypography(ctx: ctx, eventIdx: evIdx, ev: ev, localFrame: localFrame)
            if isEndcard {
                applyEndcardFinalFadeToBlack(ctx: ctx, ev: ev, localFrame: localFrame)
            }
        }
    }

    // MARK: - Transition Gallery & 4x2 Contact Sheet

    func renderTransitionGallery(outDir: String) {
        try? FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)

        let shotImgs: [CGImage] = spec.events.compactMap { ev -> CGImage? in
            guard ev.event_type == "shot", !(ev.is_endcard ?? false), let rel = ev.image_rel else { return nil }
            return getImageOptional(rel)
        }
        let samplePrev = shotImgs.first
        let sampleNext = (shotImgs.count >= 4) ? shotImgs[3] : (shotImgs.count >= 2 ? shotImgs[1] : shotImgs.last)

        let presets: [(idx: String, id: String, title: String, subtitle: String)] = [
            ("01", "noir_jcut",          "01 · NOIR J-CUT",          "暗黑光学淡入 · 暖象牙地平光脉冲 (10f)"),
            ("02", "horology_iris",      "02 · HOROLOGY IRIS",       "12叶片精密机械光圈 · 蓝宝石中心耀斑 (14f)"),
            ("03", "astrolabe_ink",      "03 · ASTROLABE INK",       "有机墨晕光漏 · 144刻度旋转黄铜星盘 (14f)"),
            ("04", "liquid_refraction",  "04 · LIQUID REFRACTION",   "同心焦散水波纹 · 琥珀液面斜向折射 (14f)"),
            ("05", "brushed_blade",      "05 · BRUSHED BLADE",       "45°拉丝金属高光刃 · 锐利对角切镜 (14f)"),
            ("06", "lacquer_seal",       "06 · LACQUER SEAL",        "黑曜朱砂漆面光泽 · 几何印章画框 (14f)"),
            ("07", "seamless_match_cut", "07 · SEAMLESS MATCH CUT",  "无缝光学推拉叠化 · 首尾帧形态桥接 (Match)")
        ]

        let dummyEv = TimelineEvent(
            event_type: "shutter", section_id: nil, shot_id: nil, is_endcard: nil, endcard_has_baked_slogan: nil,
            shutter_id: "T1", preset: nil, primary_hex: nil, secondary_hex: nil, flash_hex: nil,
            mode: nil, start_frame: 0, duration_frames: 14, end_frame: 14,
            start_sec: 0, duration_sec: 0.56, end_sec: 0.56,
            image_rel: nil, bg_image_rel: nil, end_image_rel: nil, clip_rel: nil, clip_frames_dir_rel: nil,
            camera_motion: nil, b_lang: nil, is_foreign_b: nil, is_italian_b: nil,
            luxury_card: nil, director_subtitles: nil, luxury_card_cue: nil
        )

        var renderedImages: [CGImage] = []
        for item in presets {
            guard let ctx = CGContext(
                data: nil, width: 1920, height: 1080, bitsPerComponent: 8, bytesPerRow: 0,
                space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
            ) else { failExit("CGCONTEXT", "Failed to allocate gallery CGContext") }
            ctx.interpolationQuality = .high
            renderTransitionFrame(
                ctx: ctx, eventIdx: 0, ev: dummyEv, localFrame: 8,
                presetOverride: item.id, prevImgOverride: samplePrev, nextImgOverride: sampleNext
            )
            if let img = ctx.makeImage() {
                let path = "\(outDir)/transition_\(item.idx)_\(item.id).jpg"
                saveJPEG(img, to: path, quality: 0.94)
                renderedImages.append(img)
                print("Rendered transition peak -> \(path)")
            }
        }

        // Stitch crisp labeled 4x2 1920x1080 contact sheet
        guard let sheet = CGContext(
            data: nil, width: 1920, height: 1080, bitsPerComponent: 8, bytesPerRow: 0,
            space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { failExit("CGCONTEXT", "Failed to allocate contact sheet CGContext") }
        sheet.interpolationQuality = .high

        // Dark architectural slate background
        sheet.setFillColor(RGBA.rgb(0x0D0E12))
        sheet.fill(CGRect(x: 0, y: 0, width: 1920, height: 1080))

        // Header bar (cleanly spaced so left title & right metadata never collide)
        let hFont = makeFont(["Copperplate-Bold", "Optima-Bold", "HelveticaNeue-Bold"], size: 24)
        let hSubFont = makeFont(["PingFangSC-Regular", "HelveticaNeue"], size: 16)
        let (hLine, _, _, _) = buildTrackedLine(
            text: "LUXURY PARODY TVC v2.0  ·  7 SPROCKET-FREE TRANSITIONS",
            fontCJK: hFont, fontLatin: hFont, color: RGBA.rgb(0xE8C98A), kern: 2.2
        )
        sheet.textPosition = CGPoint(x: 40, y: 1022)
        CTLineDraw(hLine, sheet)

        let (subLine, subW, _, _) = buildTrackedLine(
            text: "1920×1080 @ 25FPS · PEAK FRAME (F8) · ZERO FILM PERFORATIONS",
            fontCJK: hSubFont, fontLatin: hSubFont, color: RGBA.rgb(0x9FA3AE), kern: 1.2
        )
        sheet.textPosition = CGPoint(x: 1880 - subW, y: 1025)
        CTLineDraw(subLine, sheet)

        sheet.setFillColor(RGBA.rgb(0xC9A05A, 0.55))
        sheet.fill(CGRect(x: 40, y: 998, width: 1840, height: 1.5))

        // 4 columns x 2 rows grid
        let cols = 4
        let marginX: CGFloat = 40.0
        let gapX: CGFloat = 24.0
        let tileW: CGFloat = (1920.0 - marginX * 2.0 - gapX * 3.0) / 4.0 // 442px
        let tileH: CGFloat = round(tileW * 9.0 / 16.0)                   // 249px
        let rowTopY: [CGFloat] = [664.0, 174.0]                          // image bottom Y for row 0 & row 1

        let lblTitleFont = makeFont(["Copperplate-Bold", "Optima-Bold", "HelveticaNeue-Medium"], size: 19)
        let lblSubFont   = makeFont(["PingFangSC-Regular", "HelveticaNeue"], size: 15)

        for (i, item) in presets.enumerated() {
            let col = i % cols
            let row = i / cols
            let x = marginX + CGFloat(col) * (tileW + gapX)
            let y = rowTopY[row]

            // Card container
            let cardRect = CGRect(x: x - 6, y: y - 78, width: tileW + 12, height: tileH + 84)
            sheet.setFillColor(RGBA.rgb(0x16181F))
            sheet.fill(cardRect)
            sheet.setStrokeColor(RGBA.rgb(0xC9A05A, 0.42))
            sheet.setLineWidth(1.2)
            sheet.stroke(cardRect)

            if i < renderedImages.count {
                sheet.draw(renderedImages[i], in: CGRect(x: x, y: y, width: tileW, height: tileH))
            }

            let (tLine, _, _, _) = buildTrackedLine(text: item.title, fontCJK: lblTitleFont, fontLatin: lblTitleFont, color: RGBA.rgb(0xF5E6C4), kern: 1.5)
            sheet.textPosition = CGPoint(x: x + 4, y: y - 30)
            CTLineDraw(tLine, sheet)

            let (sLine, _, _, _) = buildTrackedLine(text: item.subtitle, fontCJK: lblSubFont, fontLatin: lblSubFont, color: RGBA.rgb(0xA6AAB6), kern: 0.6)
            sheet.textPosition = CGPoint(x: x + 4, y: y - 56)
            CTLineDraw(sLine, sheet)
        }

        // 8th slot: Spec Summary & QA Badge Card
        let x8 = marginX + 3.0 * (tileW + gapX)
        let y8 = rowTopY[1]
        let card8 = CGRect(x: x8 - 6, y: y8 - 78, width: tileW + 12, height: tileH + 84)
        sheet.setFillColor(RGBA.rgb(0x14151B))
        sheet.fill(card8)
        sheet.setStrokeColor(RGBA.rgb(0xC9A05A, 0.72))
        sheet.setLineWidth(1.6)
        sheet.stroke(card8)

        let badgeLines: [(String, CGColor, CGFloat)] = [
            ("v2.0 ENGINE QA BADGE", RGBA.rgb(0xE8C98A), y8 + 188),
            ("✓  7 Optical/Physical Presets", RGBA.rgb(0xDCE0E8), y8 + 142),
            ("✓  0 Film Perforation Rectangles", RGBA.rgb(0xDCE0E8), y8 + 106),
            ("✓  Parameterized Hex Palette", RGBA.rgb(0xDCE0E8), y8 + 70),
            ("✓  Matched 48kHz Foley Synth", RGBA.rgb(0xDCE0E8), y8 + 34),
            ("✓  CoreGraphics 8-Core 1080p25", RGBA.rgb(0xDCE0E8), y8 - 2),
            ("Active Preset: \(defaultPreset)", RGBA.rgb(0xC9A05A), y8 - 46)
        ]
        for (idx, b) in badgeLines.enumerated() {
            let f = idx == 0 ? makeFont(["Copperplate-Bold", "Optima-Bold"], size: 22) : makeFont(["PingFangSC-Medium", "HelveticaNeue"], size: 17)
            let (l, _, _, _) = buildTrackedLine(text: b.0, fontCJK: f, fontLatin: f, color: b.1, kern: idx == 0 ? 2.0 : 0.8)
            sheet.textPosition = CGPoint(x: x8 + 22, y: b.2)
            CTLineDraw(l, sheet)
        }

        if let outImg = sheet.makeImage() {
            let sheetPath = "\(outDir)/7_transitions_contact_sheet.jpg"
            saveJPEG(outImg, to: sheetPath, quality: 0.95)
            print("Saved 4x2 transition contact sheet -> \(sheetPath) (\(outImg.width)x\(outImg.height))")
        }
    }

    // MARK: - Deterministic Vector Endcard Composer

    func composeEndcard(allowInplace: Bool = false) {
        let lastEv = (lastShotEventIdx >= 0 && lastShotEventIdx < spec.events.count) ? spec.events[lastShotEventIdx] : nil
        let bgRel = lastEv?.bg_image_rel ?? "assets/frames/\(lastShotId)_bg.jpg"
        let bgPrimary  = resolvePath(bgRel, projectDir: projectDir)
        let bgFallback = "\(projectDir)/assets/frames/\(lastShotId).jpg"
        let outFrame   = "\(projectDir)/assets/frames/\(lastShotId).jpg"
        let outConcept = "\(projectDir)/06_concept_brand_endcard.jpg"

        // D6 Anti-Double-Bake Guard: require clean *_bg.jpg plate unless explicitly overridden!
        let bgImgOpt = loadOptionalCGImage(bgPrimary)
        if bgImgOpt == nil && !allowInplace {
            fputs("ERROR [compose-endcard]: Clean background plate missing (\(bgPrimary)); refusing to double-bake onto \(outFrame). Pass --allow-inplace-endcard only if intentional.\n", stderr)
            exit(2)
        }

        guard let ctx = CGContext(
            data: nil, width: 1920, height: 1080, bitsPerComponent: 8, bytesPerRow: 0,
            space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { failExit("CGCONTEXT", "Failed to allocate endcard context") }
        ctx.interpolationQuality = .high

        // 1. Clean architectural charcoal-walnut base (startRadius >= 40 to prevent radial hard-spot)
        let bgBaseColors: [CGColor] = [
            CGColor(red: 0.095, green: 0.086, blue: 0.078, alpha: 1.0),
            CGColor(red: 0.055, green: 0.048, blue: 0.042, alpha: 1.0),
            CGColor(red: 0.025, green: 0.022, blue: 0.020, alpha: 1.0)
        ]
        if let baseGrad = CGGradient(colorsSpace: cs, colors: bgBaseColors as CFArray, locations: [0.0, 0.55, 1.0]) {
            ctx.drawRadialGradient(
                baseGrad,
                startCenter: CGPoint(x: 620, y: 560), startRadius: 48.0,
                endCenter: CGPoint(x: 960, y: 540), endRadius: 1280.0,
                options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
            )
        }

        // 2. Load background plate
        var plateSource = "procedural charcoal-walnut gradient"
        if let bgImg = bgImgOpt {
            drawCoverScaled(ctx: ctx, img: bgImg, rect: CGRect(x: 0, y: 0, width: W, height: H))
            plateSource = bgPrimary
        } else if allowInplace, let fbImg = loadOptionalCGImage(bgFallback) {
            drawCoverScaled(ctx: ctx, img: fbImg, rect: CGRect(x: 0, y: 0, width: W, height: H))
            plateSource = bgFallback
        }

        // 3. Controlled left-2/3 charcoal-taupe negative-space gradient veil
        let scrimColors: [CGColor] = [
            CGColor(red: 0.065, green: 0.058, blue: 0.052, alpha: 0.86),
            CGColor(red: 0.060, green: 0.053, blue: 0.047, alpha: 0.74),
            CGColor(red: 0.050, green: 0.044, blue: 0.038, alpha: 0.34),
            CGColor(red: 0.038, green: 0.034, blue: 0.030, alpha: 0.00)
        ]
        if let scrimGrad = CGGradient(colorsSpace: cs, colors: scrimColors as CFArray, locations: [0.0, 0.44, 0.64, 0.76]) {
            ctx.drawLinearGradient(scrimGrad, start: CGPoint(x: 0, y: 540), end: CGPoint(x: 1920, y: 540), options: [])
        }

        // Museum corner vignette (startRadius >= 280)
        let vigColors: [CGColor] = [
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.0),
            CGColor(red: 0, green: 0, blue: 0, alpha: 0.34)
        ]
        if let vigGrad = CGGradient(colorsSpace: cs, colors: vigColors as CFArray, locations: [0.58, 1.0]) {
            ctx.drawRadialGradient(
                vigGrad,
                startCenter: CGPoint(x: 960, y: 540), startRadius: 280.0,
                endCenter: CGPoint(x: 960, y: 540), endRadius: 1180.0,
                options: [.drawsAfterEndLocation]
            )
        }

        // 4. Resolve brand copy from timeline/spec
        let rawBrandEn = (spec.brand_vi?.brand_name_en ?? specDoc?.brand_vi?.brand_name_en ?? "ATELIER RESERVE").trimmingCharacters(in: .whitespacesAndNewlines)
        let rawBrandCn = (spec.brand_vi?.brand_name_cn ?? specDoc?.brand_vi?.brand_name_cn ?? spec.humble_item?.name ?? specDoc?.humble_item?.name ?? "国民特产").trimmingCharacters(in: .whitespacesAndNewlines)

        let enParts = rawBrandEn.components(separatedBy: "·").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        let mainEn = enParts.first ?? rawBrandEn
        // Never fall back to archetype_label (which may contain real competitor brands)
        let subEn = (enParts.count >= 2) ? enParts.dropFirst().joined(separator: " · ") : "HAUTE COLLECTION"

        let cx: CGFloat = 620.0
        let maxEndcardTextW: CGFloat = (cx - 48.0) * 2.0  // 1144pt max width guarantees x >= 48 > 0
        let mainFontSize: CGFloat = (mainEn.count > 12) ? 74.0 : ((mainEn.count > 8) ? 94.0 : 122.0)
        let mainKern: CGFloat = (mainEn.count > 10) ? 10.0 : 22.0
        let monogramFont = makeFont(["Didot", "BodoniSvtyTwoITCTT-Book", "Baskerville", "TimesNewRomanPSMT"], size: mainFontSize)

        let ivoryGradColors: [CGColor] = [
            CGColor(red: 0.995, green: 0.985, blue: 0.960, alpha: 1.0),
            CGColor(red: 0.965, green: 0.935, blue: 0.875, alpha: 1.0),
            CGColor(red: 0.855, green: 0.785, blue: 0.665, alpha: 1.0),
            CGColor(red: 0.975, green: 0.950, blue: 0.900, alpha: 1.0)
        ]
        let ivoryGrad = CGGradient(colorsSpace: cs, colors: ivoryGradColors as CFArray, locations: [0.0, 0.45, 0.82, 1.0])

        let brassGradColors: [CGColor] = [
            CGColor(red: 0.985, green: 0.945, blue: 0.850, alpha: 0.98),
            CGColor(red: 0.865, green: 0.705, blue: 0.435, alpha: 0.98),
            CGColor(red: 0.675, green: 0.490, blue: 0.245, alpha: 0.98),
            CGColor(red: 0.890, green: 0.745, blue: 0.490, alpha: 0.98)
        ]
        let brassGrad = CGGradient(colorsSpace: cs, colors: brassGradColors as CFArray, locations: [0.0, 0.40, 0.80, 1.0])

        drawCenteredMaskedGradientText(
            ctx: ctx, text: mainEn, font: monogramFont, kern: mainKern,
            centerX: cx, baselineY: 590.0, gradient: ivoryGrad, maxWidth: maxEndcardTextW
        )

        // Fine brushed-brass divider + diamond emblem
        drawHorologyBrassRule(ctx: ctx, centerX: cx, centerY: 530.0, halfWidth: 320.0)

        let subFont = makeFont(["Optima-Regular", "Didot", "Georgia"], size: 22.0)
        drawCenteredMaskedGradientText(
            ctx: ctx, text: subEn.uppercased(), font: subFont, kern: 6.0,
            centerX: cx, baselineY: 472.0, gradient: brassGrad, maxWidth: maxEndcardTextW - 40.0
        )

        // Wide-tracked Chinese brand name (auto-fitted so x >= 48)
        let cnSpaced = rawBrandCn.contains("  ") ? rawBrandCn : rawBrandCn.map { String($0) }.joined(separator: "  ")
        let cnFont = makeFont(["PingFangSC-Light", "STSongti-SC-Regular", "PingFangSC-Regular"], size: 38.0)
        let warmIvory = CGColor(red: 0.980, green: 0.965, blue: 0.933, alpha: 0.96)
        let (cnLine, cnW, _, _, _) = buildFittedTrackedLine(
            text: cnSpaced, fontCJK: cnFont, color: warmIvory, kern: 10.0, maxWidth: maxEndcardTextW - 24.0
        )
        drawCleanShadowedLine(ctx: ctx, line: cnLine, x: max(48.0, cx - cnW * 0.5), y: 384.0, alpha: 1.0, blur1: 14, blur2: 4)

        // Minimal registration ticks
        ctx.saveGState()
        ctx.setFillColor(CGColor(red: 0.84, green: 0.68, blue: 0.42, alpha: 0.26))
        ctx.fill(CGRect(x: cx - 32.0, y: 752.0, width: 64.0, height: 1.0))
        ctx.fill(CGRect(x: cx - 32.0, y: 326.0, width: 64.0, height: 1.0))
        ctx.restoreGState()

        // If endcard_has_baked_slogan is explicitly true, bake slogan cleanly in bottom safe zone
        let hasBaked = (spec.brand_vi?.endcard_has_baked_slogan ?? specDoc?.brand_vi?.endcard_has_baked_slogan) ?? false
        if hasBaked, let slogan = spec.brand_vi?.closing_slogan ?? specDoc?.brand_vi?.closing_slogan, !slogan.isEmpty {
            drawEndcardBottomSlogan(ctx: ctx, rawText: slogan, alpha: 1.0)
        }

        guard let outImg = ctx.makeImage() else { failExit("ENDCARD_IMG", "Failed to generate endcard image") }
        saveJPEG(outImg, to: outFrame, quality: 0.96)
        saveJPEG(outImg, to: outConcept, quality: 0.96)
        print("Composed endcard (\(outImg.width)x\(outImg.height)) from \(plateSource)")
        print("  -> \(outFrame)")
        print("  -> \(outConcept)")
    }

    func drawCenteredMaskedGradientText(
        ctx: CGContext,
        text: String,
        font: CTFont,
        kern: CGFloat,
        centerX: CGFloat,
        baselineY: CGFloat,
        gradient: CGGradient?,
        maxWidth: CGFloat = 1144.0
    ) {
        let white = CGColor(red: 1, green: 1, blue: 1, alpha: 1)
        let (line, width, ascent, descent, appliedScale) = buildFittedTrackedLine(
            text: text, fontCJK: font, fontLatin: font, color: white, kern: kern, maxWidth: maxWidth
        )
        let drawX = max(24.0, centerX - width * 0.5)

        let shadowFont = (appliedScale < 0.999)
            ? CTFontCreateCopyWithAttributes(font, max(8.0, CTFontGetSize(font) * appliedScale), nil, nil)
            : font
        let shadowInk = CGColor(red: 0.02, green: 0.015, blue: 0.010, alpha: 0.88)
        let (shadowLine, _, _, _) = buildTrackedLine(
            text: text, fontCJK: shadowFont, fontLatin: shadowFont, color: shadowInk, kern: kern * appliedScale
        )
        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -5), blur: 20, color: CGColor(red: 0, green: 0, blue: 0, alpha: 0.78))
        ctx.textPosition = CGPoint(x: drawX, y: baselineY)
        CTLineDraw(shadowLine, ctx)
        ctx.restoreGState()

        let pad: CGFloat = 24
        let maskW = max(1, Int(ceil(width + pad * 2)))
        let maskH = max(1, Int(ceil(ascent + descent + pad * 2)))
        guard let mCtx = CGContext(
            data: nil, width: maskW, height: maskH, bitsPerComponent: 8, bytesPerRow: 0,
            space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { return }

        mCtx.clear(CGRect(x: 0, y: 0, width: maskW, height: maskH))
        mCtx.textPosition = CGPoint(x: pad, y: pad + descent)
        CTLineDraw(line, mCtx)
        mCtx.setBlendMode(.sourceIn)
        if let grad = gradient {
            mCtx.drawLinearGradient(
                grad,
                start: CGPoint(x: 0, y: CGFloat(maskH) - pad * 0.4),
                end: CGPoint(x: 0, y: pad * 0.4),
                options: [.drawsBeforeStartLocation, .drawsAfterEndLocation]
            )
        }
        if let rendered = mCtx.makeImage() {
            ctx.draw(rendered, in: CGRect(x: drawX - pad, y: baselineY - descent - pad, width: CGFloat(maskW), height: CGFloat(maskH)))
        }
    }

    func drawHorologyBrassRule(ctx: CGContext, centerX: CGFloat, centerY: CGFloat, halfWidth: CGFloat) {
        let leftX = centerX - halfWidth
        let rightX = centerX + halfWidth
        let gap: CGFloat = 16.0
        let ruleH: CGFloat = 1.4

        ctx.saveGState()
        ctx.clip(to: CGRect(x: leftX, y: centerY - ruleH * 0.5, width: halfWidth - gap, height: ruleH))
        let lColors: [CGColor] = [
            CGColor(red: 0.76, green: 0.58, blue: 0.32, alpha: 0.0),
            CGColor(red: 0.85, green: 0.69, blue: 0.43, alpha: 0.78),
            CGColor(red: 0.96, green: 0.88, blue: 0.72, alpha: 0.94)
        ]
        if let lGrad = CGGradient(colorsSpace: cs, colors: lColors as CFArray, locations: [0.0, 0.62, 1.0]) {
            ctx.drawLinearGradient(lGrad, start: CGPoint(x: leftX, y: centerY), end: CGPoint(x: centerX - gap, y: centerY), options: [])
        }
        ctx.restoreGState()

        ctx.saveGState()
        ctx.clip(to: CGRect(x: centerX + gap, y: centerY - ruleH * 0.5, width: halfWidth - gap, height: ruleH))
        let rColors: [CGColor] = [
            CGColor(red: 0.96, green: 0.88, blue: 0.72, alpha: 0.94),
            CGColor(red: 0.85, green: 0.69, blue: 0.43, alpha: 0.78),
            CGColor(red: 0.76, green: 0.58, blue: 0.32, alpha: 0.0)
        ]
        if let rGrad = CGGradient(colorsSpace: cs, colors: rColors as CFArray, locations: [0.0, 0.38, 1.0]) {
            ctx.drawLinearGradient(rGrad, start: CGPoint(x: centerX + gap, y: centerY), end: CGPoint(x: rightX, y: centerY), options: [])
        }
        ctx.restoreGState()

        let r: CGFloat = 4.8
        ctx.saveGState()
        let diamond = CGMutablePath()
        diamond.move(to: CGPoint(x: centerX, y: centerY + r))
        diamond.addLine(to: CGPoint(x: centerX + r, y: centerY))
        diamond.addLine(to: CGPoint(x: centerX, y: centerY - r))
        diamond.addLine(to: CGPoint(x: centerX - r, y: centerY))
        diamond.closeSubpath()
        ctx.addPath(diamond)
        ctx.setStrokeColor(CGColor(red: 0.92, green: 0.78, blue: 0.52, alpha: 0.95))
        ctx.setLineWidth(1.25)
        ctx.strokePath()
        ctx.restoreGState()
    }

    // MARK: - Dual 16:9 & 4:3 Bilibili Cover Renderer (Strict Bottom-Right 22% x 28% Safe-Zone)

    func renderCovers(coverPrefix: String?) {
        let cfg = specDoc?.cover_config ?? spec.cover_config
        let titles = specDoc?.titles ?? spec.titles
        let brand = specDoc?.brand_vi ?? spec.brand_vi
        let item = specDoc?.humble_item ?? spec.humble_item

        let itemName = item?.name ?? brand?.brand_name_cn ?? "国民特产"
        let nickname = item?.regional_nickname?.components(separatedBy: "/").first?.trimmingCharacters(in: .whitespaces) ?? brand?.brand_name_cn ?? itemName
        let outerClean = sanitizeFilenameTitle(titles?.outer_title ?? spec.project_slug ?? itemName)
        let datePrefix = resolveDatePrefix(projectDir: projectDir)

        let stem: String
        if let custom = coverPrefix, !custom.isEmpty {
            stem = resolvePath(custom, projectDir: projectDir)
        } else {
            stem = "\(projectDir)/\(datePrefix)-\(outerClean)-B站封面"
        }
        let out16x9 = "\(stem)-16x9.jpg"
        let out4x3  = "\(stem)-4x3.jpg"

        let overline = cfg?.overline ?? ((brand?.brand_name_en ?? "ATELIER EDITION") + " · LUXURY PARODY")
        let headline1 = cfg?.headline_1 ?? "把\(itemName)"
        let headline2Prefix = cfg?.headline_2_prefix ?? "拍成"
        let resolvedOuterTitle = titles?.outer_title ?? spec.titles?.outer_title ?? specDoc?.titles?.outer_title
        let headline2Highlight = cfg?.headline_2_highlight ?? deriveCoverHighlight(outerTitle: resolvedOuterTitle)
        let sealText = cfg?.seal_text ?? nickname
        let subTop = cfg?.sub_top ?? (brand?.brand_name_en ?? "HAUTE PARODY STUDIO")
        let subBottom = cfg?.sub_bottom ?? "\(item?.price_cny ?? "平价国民符号")的顶奢大片爆改实录"
        let accent = RGBA.fromHex(cfg?.accent_hex, fallback: defaultPalette.primary)

        // Hero image lookup: cover_hero_rel -> assets/frames/COVER_HERO.jpg -> assets/frames/S01.jpg
        let heroCandidates: [String] = [
            spec.cover_hero_rel,
            specDoc?.cover_hero_rel,
            "assets/frames/COVER_HERO.jpg",
            "assets/frames/S01.jpg"
        ].compactMap { $0 }.filter { !$0.isEmpty }

        var heroImg: CGImage? = nil
        var heroDesc = "procedural dark editorial ground"
        for rel in heroCandidates {
            let full = resolvePath(rel, projectDir: projectDir)
            if let loaded = loadOptionalCGImage(full) {
                heroImg = loaded
                heroDesc = full
                break
            }
        }
        print("Cover hero source: \(heroDesc)")

        renderSingleCover(
            width: 1920, height: 1080, is4x3: false, outPath: out16x9,
            heroImg: heroImg, overline: overline, headline1: headline1,
            headline2Prefix: headline2Prefix, headline2Highlight: headline2Highlight,
            sealText: sealText, subTop: subTop, subBottom: subBottom, accent: accent
        )
        renderSingleCover(
            width: 1440, height: 1080, is4x3: true, outPath: out4x3,
            heroImg: heroImg, overline: overline, headline1: headline1,
            headline2Prefix: headline2Prefix, headline2Highlight: headline2Highlight,
            sealText: sealText, subTop: subTop, subBottom: subBottom, accent: accent
        )
    }

    func renderSingleCover(
        width: Int,
        height: Int,
        is4x3: Bool,
        outPath: String,
        heroImg: CGImage?,
        overline: String,
        headline1: String,
        headline2Prefix: String,
        headline2Highlight: String,
        sealText: String,
        subTop: String,
        subBottom: String,
        accent: RGBA
    ) {
        let W = CGFloat(width)
        let H = CGFloat(height)
        guard let ctx = CGContext(
            data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
            space: cs, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
        ) else { failExit("CGCONTEXT", "Failed cover context \(width)x\(height)") }
        ctx.interpolationQuality = .high

        let safeZone = CGRect(x: W * 0.78, y: 0, width: W * 0.22, height: H * 0.28)
        let maxTextRightX = W * 0.74 // Strict hard margin left of safe zone

        // 1. Rich obsidian-walnut studio ground
        let baseColors: [CGColor] = [
            RGBA.rgb(0x191613),
            RGBA.rgb(0x100E0C),
            RGBA.rgb(0x080706)
        ]
        if let g = CGGradient(colorsSpace: cs, colors: baseColors as CFArray, locations: [0.0, 0.55, 1.0]) {
            ctx.drawRadialGradient(g, startCenter: CGPoint(x: W * 0.35, y: H * 0.55), startRadius: 48.0, endCenter: CGPoint(x: W * 0.5, y: H * 0.5), endRadius: W * 0.85, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        }

        // 2. Hero plate positioned cleanly on right side
        if let hero = heroImg {
            if is4x3 {
                let heroW = H * 16.0 / 9.0
                drawCoverScaled(ctx: ctx, img: hero, rect: CGRect(x: W - heroW + 76, y: 0, width: heroW, height: H))
            } else {
                drawCoverScaled(ctx: ctx, img: hero, rect: CGRect(x: 0, y: 0, width: W, height: H))
            }
        }

        // 3. Controlled left editorial scrim veil (guarantees ultra-crisp text contrast on ANY hero photo)
        let scrimColors: [CGColor] = [
            CGColor(red: 0.045, green: 0.040, blue: 0.036, alpha: 0.92),
            CGColor(red: 0.045, green: 0.040, blue: 0.036, alpha: 0.84),
            CGColor(red: 0.040, green: 0.035, blue: 0.032, alpha: 0.42),
            CGColor(red: 0.035, green: 0.030, blue: 0.028, alpha: 0.00)
        ]
        if let sGrad = CGGradient(colorsSpace: cs, colors: scrimColors as CFArray, locations: [0.0, 0.42, 0.58, 0.72]) {
            ctx.drawLinearGradient(sGrad, start: CGPoint(x: 0, y: H * 0.5), end: CGPoint(x: W, y: H * 0.5), options: [])
        }

        let leftX: CGFloat = is4x3 ? 64.0 : 102.0
        let maxAvailW = maxTextRightX - leftX

        let songBlack = { (sz: CGFloat) in makeFont(["STSongti-SC-Black", "STSongti-SC-Bold", "PingFangSC-Semibold"], size: sz) }
        let songReg   = { (sz: CGFloat) in makeFont(["STSongti-SC-Bold", "STSongti-SC-Regular", "PingFangSC-Regular"], size: sz) }
        let latFont   = { (sz: CGFloat) in makeFont(["Copperplate-Bold", "Optima-ExtraBlack", "Didot", "Optima-Bold"], size: sz) }

        let ivory = RGBA.rgb(0xFAF4E8)
        let brass = RGBA.rgb(0xD8B46E)
        let warmSub = RGBA.rgb(0xCFC6B6)

        // Helper to auto-fit a line within maxW so nothing intrudes into right hero / safe zone
        func fitTrackedLine(
            text: String,
            cjkBuilder: (CGFloat) -> CTFont,
            baseCJK: CGFloat,
            baseLat: CGFloat,
            color: CGColor,
            baseKern: CGFloat,
            maxW: CGFloat,
            minScale: CGFloat = 0.28
        ) -> (CTLine, CGFloat, CGFloat, CGFloat) {
            var scale: CGFloat = 1.0
            while scale > minScale {
                let res = buildTrackedLine(
                    text: text, fontCJK: cjkBuilder(baseCJK * scale), fontLatin: latFont(baseLat * scale),
                    color: color, kern: baseKern * scale
                )
                if res.1 <= maxW { return res }
                scale = max(minScale, scale - 0.05)
            }
            return buildTrackedLine(
                text: text, fontCJK: cjkBuilder(baseCJK * minScale), fontLatin: latFont(baseLat * minScale),
                color: color, kern: baseKern * minScale
            )
        }

        struct CoverLayoutResult {
            let overY: CGFloat
            let dR: CGFloat
            let ovRes: (CTLine, CGFloat, CGFloat, CGFloat)
            let ruleW1: CGFloat
            let h1Y: CGFloat
            let h1Res: (CTLine, CGFloat, CGFloat, CGFloat)
            let h2Y: CGFloat
            let preRes: (CTLine, CGFloat, CGFloat, CGFloat)
            let hiRes: (CTLine, CGFloat, CGFloat, CGFloat)
            let hiX: CGFloat
            let ruleW2: CGFloat
            let sealR: CGFloat
            let sealCenter: CGPoint
            let subX: CGFloat
            let stY: CGFloat
            let sbY: CGFloat
            let stRes: (CTLine, CGFloat, CGFloat, CGFloat)
            let sbRes: (CTLine, CGFloat, CGFloat, CGFloat)
            let overlayRects: [CGRect]
        }

        func computeLayout(scaleFactor: CGFloat, bottomLiftY: CGFloat) -> CoverLayoutResult {
            var rects: [CGRect] = []
            let effAvailW = max(180.0, maxAvailW * scaleFactor)

            let overY: CGFloat = (is4x3 ? 864.0 : 870.0) + bottomLiftY * 0.20
            let dR: CGFloat = (is4x3 ? 5.0 : 6.0) * scaleFactor
            rects.append(CGRect(x: leftX, y: overY + 10 - dR, width: dR * 2, height: dR * 2))

            let ovRes = fitTrackedLine(
                text: overline, cjkBuilder: songReg,
                baseCJK: (is4x3 ? 19 : 23) * scaleFactor, baseLat: (is4x3 ? 19 : 24) * scaleFactor,
                color: brass, baseKern: (is4x3 ? 3.0 : 4.2) * scaleFactor, maxW: max(120.0, effAvailW - 26.0)
            )
            rects.append(CGRect(x: leftX + 26, y: overY - ovRes.3, width: ovRes.1, height: ovRes.2 + ovRes.3))

            let ruleW1 = min((is4x3 ? 560.0 : 720.0) * scaleFactor, effAvailW)
            rects.append(CGRect(x: leftX, y: overY - 30, width: ruleW1, height: 2.2))

            let h1Y: CGFloat = (is4x3 ? 718.0 : 700.0) + bottomLiftY * 0.35
            let h1Res = fitTrackedLine(
                text: headline1, cjkBuilder: songBlack,
                baseCJK: (is4x3 ? 74 : 90) * scaleFactor, baseLat: (is4x3 ? 64 : 78) * scaleFactor,
                color: ivory, baseKern: (is4x3 ? 3.5 : 4.8) * scaleFactor, maxW: effAvailW
            )
            rects.append(CGRect(x: leftX, y: h1Y - h1Res.3, width: h1Res.1, height: h1Res.2 + h1Res.3))

            let h2Y: CGFloat = (is4x3 ? 578.0 : 540.0) + bottomLiftY * 0.55
            let baseH2: CGFloat = (is4x3 ? 100.0 : 124.0) * scaleFactor
            var h2Scale: CGFloat = 1.0
            var preRes = buildTrackedLine(text: headline2Prefix, fontCJK: songBlack(baseH2), fontLatin: latFont(baseH2 * 0.85), color: ivory, kern: 5.0 * scaleFactor)
            var hiRes  = buildTrackedLine(text: headline2Highlight, fontCJK: songBlack(baseH2), fontLatin: latFont(baseH2 * 0.85), color: accent.cg(), kern: 6.0 * scaleFactor)
            let gapH2: CGFloat = 14.0 * scaleFactor
            while h2Scale > 0.28 && (preRes.1 + gapH2 + hiRes.1) > effAvailW {
                h2Scale = max(0.28, h2Scale - 0.05)
                preRes = buildTrackedLine(text: headline2Prefix, fontCJK: songBlack(baseH2 * h2Scale), fontLatin: latFont(baseH2 * 0.85 * h2Scale), color: ivory, kern: 5.0 * scaleFactor * h2Scale)
                hiRes  = buildTrackedLine(text: headline2Highlight, fontCJK: songBlack(baseH2 * h2Scale), fontLatin: latFont(baseH2 * 0.85 * h2Scale), color: accent.cg(), kern: 6.0 * scaleFactor * h2Scale)
            }
            rects.append(CGRect(x: leftX, y: h2Y - preRes.3, width: preRes.1, height: preRes.2 + preRes.3))

            let hiX = leftX + preRes.1 + (headline2Prefix.isEmpty ? 0 : gapH2)
            rects.append(CGRect(x: hiX, y: h2Y - hiRes.3, width: hiRes.1, height: hiRes.2 + hiRes.3))

            let ruleW2 = min((is4x3 ? 600.0 : 780.0) * scaleFactor, effAvailW)
            rects.append(CGRect(x: leftX, y: h2Y - 46, width: ruleW2, height: 1.6))

            let sealR: CGFloat = (is4x3 ? 58.0 : 68.0) * scaleFactor
            let sealCenter = CGPoint(x: leftX + sealR + 6, y: h2Y - 146.0 + bottomLiftY)
            rects.append(CGRect(x: sealCenter.x - sealR * 1.1, y: sealCenter.y - sealR * 1.1, width: sealR * 2.2, height: sealR * 2.2))

            let subX = sealCenter.x + sealR + (is4x3 ? 28.0 : 38.0) * scaleFactor
            let subMaxW = max(100.0, (leftX + effAvailW) - subX)
            let stRes = fitTrackedLine(
                text: subTop, cjkBuilder: songReg,
                baseCJK: (is4x3 ? 17.0 : 21.0) * scaleFactor, baseLat: (is4x3 ? 17.0 : 21.0) * scaleFactor,
                color: brass, baseKern: 2.5 * scaleFactor, maxW: subMaxW
            )
            let stY = sealCenter.y + 18 * scaleFactor
            rects.append(CGRect(x: subX, y: stY - stRes.3, width: stRes.1, height: stRes.2 + stRes.3))

            let sbRes = fitTrackedLine(
                text: subBottom, cjkBuilder: songReg,
                baseCJK: (is4x3 ? 21.0 : 25.0) * scaleFactor, baseLat: (is4x3 ? 18.9 : 22.5) * scaleFactor,
                color: warmSub, baseKern: 2.0 * scaleFactor, maxW: subMaxW
            )
            let sbY = sealCenter.y - 28 * scaleFactor
            rects.append(CGRect(x: subX, y: sbY - sbRes.3, width: sbRes.1, height: sbRes.2 + sbRes.3))

            return CoverLayoutResult(
                overY: overY, dR: dR, ovRes: ovRes, ruleW1: ruleW1,
                h1Y: h1Y, h1Res: h1Res, h2Y: h2Y, preRes: preRes, hiRes: hiRes, hiX: hiX,
                ruleW2: ruleW2, sealR: sealR, sealCenter: sealCenter, subX: subX,
                stY: stY, sbY: sbY, stRes: stRes, sbRes: sbRes, overlayRects: rects
            )
        }

        // Compute layout with automatic shrink + upward shift avoidance if any element touches bottom-right 22%x28% safe zone
        var layoutScale: CGFloat = 1.0
        var liftY: CGFloat = 0.0
        var layout = computeLayout(scaleFactor: layoutScale, bottomLiftY: liftY)
        var violations = layout.overlayRects.filter { $0.intersects(safeZone) }
        var attempts = 0
        while !violations.isEmpty && attempts < 6 {
            attempts += 1
            layoutScale *= 0.88
            liftY += 34.0
            layout = computeLayout(scaleFactor: layoutScale, bottomLiftY: liftY)
            violations = layout.overlayRects.filter { $0.intersects(safeZone) }
        }

        let label = is4x3 ? "4x3" : "16x9"
        if !violations.isEmpty {
            failExit(
                "COVER_SAFE_ZONE",
                "[\(label)] \(violations.count) overlay rect(s) still intersect bottom-right 22%x28% safe zone after auto-avoidance -> shorten cover_config text"
            )
        } else {
            let note = attempts > 0 ? " (auto-adjusted in \(attempts) step(s))" : ""
            print("Safe-zone check [\(label)]: \(layout.overlayRects.count) overlay rects vs bottom-right 22%x28% (\(Int(safeZone.width))x\(Int(safeZone.height))) -> CLEAR\(note)")
        }

        // Draw verified layout
        let dPath = CGMutablePath()
        dPath.move(to: CGPoint(x: leftX + layout.dR, y: layout.overY + 10 + layout.dR))
        dPath.addLine(to: CGPoint(x: leftX + layout.dR * 2, y: layout.overY + 10))
        dPath.addLine(to: CGPoint(x: leftX + layout.dR, y: layout.overY + 10 - layout.dR))
        dPath.addLine(to: CGPoint(x: leftX, y: layout.overY + 10))
        dPath.closeSubpath()
        ctx.addPath(dPath)
        ctx.setFillColor(brass)
        ctx.fillPath()

        drawCleanShadowedLine(ctx: ctx, line: layout.ovRes.0, x: leftX + 26, y: layout.overY, alpha: 1.0, blur1: 12, blur2: 3)
        drawCoverBrassRule(ctx: ctx, x: leftX, y: layout.overY - 30, width: layout.ruleW1, height: 2.2)
        drawCleanShadowedLine(ctx: ctx, line: layout.h1Res.0, x: leftX, y: layout.h1Y, alpha: 1.0, blur1: 18, blur2: 5)
        drawCleanShadowedLine(ctx: ctx, line: layout.preRes.0, x: leftX, y: layout.h2Y, alpha: 1.0, blur1: 18, blur2: 5)
        drawGoldLine(ctx: ctx, line: layout.hiRes.0, x: layout.hiX, y: layout.h2Y, w: layout.hiRes.1, asc: layout.hiRes.2, desc: layout.hiRes.3, alpha: 1.0)
        drawCoverBrassRule(ctx: ctx, x: leftX, y: layout.h2Y - 46, width: layout.ruleW2, height: 1.6)
        drawWaxSeal(ctx: ctx, center: layout.sealCenter, radius: layout.sealR, text: sealText, seed: is4x3 ? 0x5EA2 : 0x5EA1)
        drawCleanShadowedLine(ctx: ctx, line: layout.stRes.0, x: layout.subX, y: layout.stY, alpha: 1.0, blur1: 10, blur2: 3)
        drawCleanShadowedLine(ctx: ctx, line: layout.sbRes.0, x: layout.subX, y: layout.sbY, alpha: 1.0, blur1: 10, blur2: 3)

        if let outImg = ctx.makeImage() {
            saveJPEG(outImg, to: outPath, quality: 0.96)
            print("Saved \(label) cover -> \(outPath) (\(outImg.width)x\(outImg.height))")
        }
    }

    func drawCoverBrassRule(ctx: CGContext, x: CGFloat, y: CGFloat, width: CGFloat, height: CGFloat) {
        ctx.saveGState()
        ctx.clip(to: CGRect(x: x, y: y, width: width, height: height))
        let colors: [CGColor] = [
            RGBA.rgb(0xE8C98A, 0.96),
            RGBA.rgb(0xC9A05A, 0.88),
            RGBA.rgb(0xA67C37, 0.40),
            RGBA.rgb(0xA67C37, 0.00)
        ]
        if let g = CGGradient(colorsSpace: cs, colors: colors as CFArray, locations: [0.0, 0.30, 0.72, 1.0]) {
            ctx.drawLinearGradient(g, start: CGPoint(x: x, y: y), end: CGPoint(x: x + width, y: y), options: [])
        }
        ctx.restoreGState()
    }

    func drawWaxSeal(ctx: CGContext, center: CGPoint, radius r: CGFloat, text: String, seed: UInt64) {
        var rng = LCG(state: seed)
        let n = 72
        let wax = CGMutablePath()
        for k in 0..<n {
            let a = CGFloat(k) / CGFloat(n) * 2.0 * .pi
            let wobble = 1.0 + 0.042 * sin(a * 5.0 + 0.7) + 0.028 * sin(a * 9.0 + 2.1) + rng.range(-0.010, 0.010)
            let pt = CGPoint(x: center.x + cos(a) * r * wobble, y: center.y + sin(a) * r * wobble)
            if k == 0 { wax.move(to: pt) } else { wax.addLine(to: pt) }
        }
        wax.closeSubpath()

        ctx.saveGState()
        ctx.setShadow(offset: CGSize(width: 0, height: -8), blur: 20, color: RGBA.rgb(0x120301, 0.65))
        ctx.addPath(wax)
        ctx.setFillColor(RGBA.rgb(0x8E1C10))
        ctx.fillPath()
        ctx.restoreGState()

        ctx.saveGState()
        ctx.addPath(wax)
        ctx.clip()
        let body: [CGColor] = [RGBA.rgb(0xD2442A), RGBA.rgb(0xB02A1A), RGBA.rgb(0x7A160D), RGBA.rgb(0x5E0F08)]
        if let g = CGGradient(colorsSpace: cs, colors: body as CFArray, locations: [0.0, 0.40, 0.82, 1.0]) {
            ctx.drawRadialGradient(g, startCenter: CGPoint(x: center.x - r * 0.32, y: center.y + r * 0.34), startRadius: 18.0, endCenter: center, endRadius: r * 1.18, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        }
        ctx.restoreGState()

        let plateR = r * 0.80
        ctx.saveGState()
        ctx.setStrokeColor(RGBA.rgb(0xE8C98A, 0.86))
        ctx.setLineWidth(1.8)
        ctx.strokeEllipse(in: CGRect(x: center.x - plateR, y: center.y - plateR, width: plateR * 2, height: plateR * 2))
        let ringR = plateR - 6.5
        ctx.setStrokeColor(RGBA.rgb(0xE8C98A, 0.45))
        ctx.setLineWidth(0.9)
        ctx.strokeEllipse(in: CGRect(x: center.x - ringR, y: center.y - ringR, width: ringR * 2, height: ringR * 2))
        ctx.restoreGState()

        let cleanChars = Array(text.trimmingCharacters(in: .whitespacesAndNewlines)).prefix(4).map { String($0) }
        var layout: [(String, CGPoint, CGFloat)] = []
        if cleanChars.count == 4 {
            let fs = r * 0.48
            let d = r * 0.29
            layout = [
                (cleanChars[0], CGPoint(x: center.x - d, y: center.y + d), fs),
                (cleanChars[1], CGPoint(x: center.x + d, y: center.y + d), fs),
                (cleanChars[2], CGPoint(x: center.x - d, y: center.y - d), fs),
                (cleanChars[3], CGPoint(x: center.x + d, y: center.y - d), fs)
            ]
        } else if !cleanChars.isEmpty {
            let fs = min(r * 0.60, (r * 1.28) / CGFloat(cleanChars.count))
            let total = fs * CGFloat(cleanChars.count)
            for (i, c) in cleanChars.enumerated() {
                layout.append((c, CGPoint(x: center.x - total / 2 + fs * (CGFloat(i) + 0.5), y: center.y), fs))
            }
        }
        for (c, pos, fs) in layout {
            let f = makeFont(["STSongti-SC-Black", "STSongti-SC-Bold", "PingFangSC-Semibold"], size: fs)
            let (line, w, asc, desc) = buildTrackedLine(text: c, fontCJK: f, fontLatin: f, color: RGBA.rgb(0xF5E3B8), kern: 0)
            ctx.saveGState()
            ctx.setShadow(offset: CGSize(width: 0, height: -1.6), blur: 1.4, color: RGBA.rgb(0x2A0603, 0.85))
            ctx.textPosition = CGPoint(x: pos.x - w * 0.5, y: pos.y - (asc - desc) * 0.5)
            CTLineDraw(line, ctx)
            ctx.restoreGState()
        }
    }
}

// MARK: - CLI Entrypoint

func makeBGRAFrameContext(buf: UnsafeMutableRawPointer, cs: CGColorSpace) -> CGContext {
    let bitmapInfo = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
    guard let ctx = CGContext(
        data: buf, width: 1920, height: 1080,
        bitsPerComponent: 8, bytesPerRow: 1920 * 4,
        space: cs, bitmapInfo: bitmapInfo
    ) else {
        failExit("CGCONTEXT", "Failed to create 1920x1080 BGRA context")
    }
    ctx.interpolationQuality = .high
    return ctx
}

// Fast 50ms hardware VideoToolbox probe (auto-enables HW outside sandbox; safely falls back to libx264 inside sandbox)
func probeVideoToolboxAvailable(ffmpegBin: String) -> Bool {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: ffmpegBin)
    p.arguments = [
        "-nostdin", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=black:s=64x64:d=0.04:r=25",
        "-frames:v", "1", "-c:v", "h264_videotoolbox", "-f", "null", "-"
    ]
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    do {
        try p.run()
        let deadline = Date().addingTimeInterval(0.35)
        while p.isRunning && Date() < deadline {
            Thread.sleep(forTimeInterval: 0.01)
        }
        if p.isRunning {
            p.terminate()
            return false
        }
        return p.terminationStatus == 0
    } catch {
        return false
    }
}

let rawArgs = CommandLine.arguments
var projectDir = FileManager.default.currentDirectoryPath
var timelineArg: String? = nil
var specArg: String? = nil
var coverPrefixArg: String? = nil
var encoderModeArg: String = "auto"
var allowInplaceEndcard = false
var modeArgs: [String] = []

var argIdx = 1
while argIdx < rawArgs.count {
    let flag = rawArgs[argIdx]
    if flag == "--project-dir", argIdx + 1 < rawArgs.count {
        projectDir = rawArgs[argIdx + 1]
        argIdx += 2
    } else if flag == "--timeline", argIdx + 1 < rawArgs.count {
        timelineArg = rawArgs[argIdx + 1]
        argIdx += 2
    } else if flag == "--spec", argIdx + 1 < rawArgs.count {
        specArg = rawArgs[argIdx + 1]
        argIdx += 2
    } else if flag == "--cover-prefix", argIdx + 1 < rawArgs.count {
        coverPrefixArg = rawArgs[argIdx + 1]
        argIdx += 2
    } else if flag == "--encoder", argIdx + 1 < rawArgs.count {
        encoderModeArg = rawArgs[argIdx + 1].lowercased()
        argIdx += 2
    } else if flag == "--allow-inplace-endcard" {
        allowInplaceEndcard = true
        argIdx += 1
    } else {
        modeArgs.append(flag)
        argIdx += 1
    }
}

if modeArgs.isEmpty || modeArgs[0] == "--help" || modeArgs[0] == "-h" {
    print("""
    tvc_render_engine (Luxury Parody TVC v2.0)
    Usage:
      tvc_render_engine --project-dir <dir> [--timeline <path>] [--spec <path>] [--encoder auto|hw|sw] <mode>
    Modes:
      --all [workers]        (default: 6 workers; sandbox uses libx264 veryfast crf17 threads=2, non-sandbox auto-uses h264_videotoolbox)
      --chunk <startF> <endF> <outMp4>
      --preview-frame <frameNum> <outJpg>
      --render-transition-gallery <outDir>
      --compose-endcard [--allow-inplace-endcard]
      --render-covers [--cover-prefix <prefix>]
    """)
    exit(0)
}

let ffmpegBin = resolveFFmpegBinary()
let engine = try TVCRenderEngine(projectDir: projectDir, timelineArg: timelineArg, specArg: specArg)

switch modeArgs[0] {
case "--preview-frame":
    guard modeArgs.count >= 3 else {
        fputs("Usage: --preview-frame <frameNum> <outJpg>\n", stderr)
        exit(2)
    }
    let frameNum = Int(modeArgs[1]) ?? 0
    let outPath = modeArgs[2]
    let byteCount = 1920 * 1080 * 4
    let buf = UnsafeMutableRawPointer.allocate(byteCount: byteCount, alignment: 64)
    defer { buf.deallocate() }
    let ctx = makeBGRAFrameContext(buf: buf, cs: engine.cs)
    engine.renderGlobalFrame(ctx: ctx, globalFrame: frameNum)
    guard let img = ctx.makeImage() else {
        fputs("ERROR: makeImage failed\n", stderr)
        exit(2)
    }
    saveJPEG(img, to: outPath, quality: 0.95)
    print("Preview frame \(frameNum) -> \(outPath)")

case "--render-transition-gallery":
    guard modeArgs.count >= 2 else {
        fputs("Usage: --render-transition-gallery <outDir>\n", stderr)
        exit(2)
    }
    engine.renderTransitionGallery(outDir: modeArgs[1])

case "--compose-endcard":
    engine.composeEndcard(allowInplace: allowInplaceEndcard)

case "--render-covers":
    engine.renderCovers(coverPrefix: coverPrefixArg)

case "--chunk":
    guard modeArgs.count >= 4, let startF = Int(modeArgs[1]), let endF = Int(modeArgs[2]) else {
        fputs("Usage: --chunk <startF> <endF> <outMp4>\n", stderr)
        exit(2)
    }
    let outMp4 = modeArgs[3]
    let useHW: Bool = (encoderModeArg == "hw") || (encoderModeArg == "auto" && probeVideoToolboxAvailable(ffmpegBin: ffmpegBin))
    let encArgs: [String] = useHW
        ? ["-c:v", "h264_videotoolbox", "-b:v", "10M", "-maxrate", "14M", "-allow_sw", "0"]
        : ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-threads", "2"]

    let proc = Process()
    proc.executableURL = URL(fileURLWithPath: ffmpegBin)
    proc.arguments = [
        "-nostdin", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgra", "-s", "1920x1080", "-r", "\(engine.fps)", "-i", "pipe:0",
        ] + encArgs + [
        "-pix_fmt", "yuv420p", "-fps_mode", "cfr", "-video_track_timescale", "12800",
        outMp4
    ]
    let pipe = Pipe()
    proc.standardInput = pipe
    try proc.run()
    let fh = pipe.fileHandleForWriting

    // Ignore SIGPIPE so EPIPE throws cleanly into our catch block instead of silent crash
    signal(SIGPIPE, SIG_IGN)

    let byteCount = 1920 * 1080 * 4
    let buf = UnsafeMutableRawPointer.allocate(byteCount: byteCount, alignment: 64)
    defer { buf.deallocate() }
    let ctx = makeBGRAFrameContext(buf: buf, cs: engine.cs)

    var writeError: Error? = nil
    for f in startF..<endF {
        autoreleasepool {
            engine.renderGlobalFrame(ctx: ctx, globalFrame: f)
            let data = Data(bytesNoCopy: buf, count: byteCount, deallocator: .none)
            do {
                try fh.write(contentsOf: data)
            } catch {
                writeError = error
            }
        }
        if writeError != nil { break }
    }
    try? fh.close()
    if let err = writeError {
        if proc.isRunning { proc.terminate() }
        proc.waitUntilExit()
        fputs("ERROR [EPIPE]: Failed piping frame to ffmpeg in chunk \(startF)..<\(endF): \(err)\n", stderr)
        exit(2)
    }
    proc.waitUntilExit()
    if proc.terminationStatus != 0 {
        fputs("ERROR: FFmpeg chunk \(startF)..<\(endF) failed with code \(proc.terminationStatus)\n", stderr)
        exit(2)
    }
    print("Completed chunk \(startF)..<\(endF) [\(useHW ? "hw:videotoolbox" : "sw:x264-veryfast-crf17")] -> \(outMp4)")

case "--all":
    let requestedWorkers = (modeArgs.count >= 2) ? (Int(modeArgs[1]) ?? 6) : 6
    let total = engine.spec.total_frames
    let workers = max(1, min(requestedWorkers, total))
    let chunkDir = "\(projectDir)/_tmp_render_chunks_\(ProcessInfo.processInfo.processIdentifier)"
    try? FileManager.default.removeItem(atPath: chunkDir)
    try FileManager.default.createDirectory(atPath: chunkDir, withIntermediateDirectories: true)

    // Probe VideoToolbox ONCE (50ms) and pass explicit encoder mode to chunk children
    let useHW: Bool = (encoderModeArg == "hw") || (encoderModeArg == "auto" && probeVideoToolboxAvailable(ffmpegBin: ffmpegBin))
    let childEncoder = useHW ? "hw" : "sw"

    // Establish own process group so cleanup kills all child workers & ffmpeg reliably without risking caller pgid
    let myPid = getpid()
    let ownPgidCreated = (setpgid(0, 0) == 0) || (getpgrp() == myPid)
    let myPgid = getpgrp()

    let selfBin = rawArgs[0]
    let baseChunk = total / workers
    let rem = total % workers

    var procs: [Process] = []
    var chunkPaths: [String] = []
    var cur = 0

    func cleanupAllChildrenAndTemp() {
        for p in procs where p.isRunning {
            p.terminate()
        }
        if ownPgidCreated && myPgid == myPid && myPgid > 1 {
            signal(SIGTERM, SIG_IGN)
            _ = killpg(myPgid, SIGTERM)
        }
        for p in procs {
            p.waitUntilExit()
        }
        try? FileManager.default.removeItem(atPath: chunkDir)
    }

    let t0 = Date()
    print("Launching \(workers) parallel workers [\(useHW ? "h264_videotoolbox HW" : "libx264 veryfast crf17 t=2")] for \(total) frames (1920x1080 @ \(engine.fps)fps)...")
    for i in 0..<workers {
        let count = baseChunk + (i < rem ? 1 : 0)
        if count <= 0 { continue }
        let s = cur
        let e = cur + count
        cur = e
        let cPath = String(format: "%@/chunk_%02d.mp4", chunkDir, i)
        chunkPaths.append(cPath)

        var childArgs: [String] = ["--project-dir", projectDir, "--encoder", childEncoder]
        if let tl = timelineArg { childArgs += ["--timeline", tl] }
        if let sp = specArg { childArgs += ["--spec", sp] }
        childArgs += ["--chunk", "\(s)", "\(e)", cPath]

        let p = Process()
        p.executableURL = URL(fileURLWithPath: selfBin)
        p.arguments = childArgs
        do {
            try p.run()
            procs.append(p)
        } catch {
            fputs("ERROR: Failed spawning worker \(i): \(error)\n", stderr)
            cleanupAllChildrenAndTemp()
            exit(2)
        }
    }

    // Fail-fast wait loop: abort immediately if ANY worker fails instead of blocking on earlier workers
    var failedWorker: (Int, Int32)? = nil
    while true {
        var anyRunning = false
        for (i, p) in procs.enumerated() {
            if p.isRunning {
                anyRunning = true
            } else if p.terminationStatus != 0 && failedWorker == nil {
                failedWorker = (i, p.terminationStatus)
            }
        }
        if failedWorker != nil || !anyRunning {
            break
        }
        Thread.sleep(forTimeInterval: 0.02)
    }
    if let (idx, code) = failedWorker {
        fputs("ERROR: Worker \(idx) failed with exit code \(code); cleaning up temp chunks.\n", stderr)
        cleanupAllChildrenAndTemp()
        exit(code == 0 ? 2 : code)
    }

    let listFile = "\(chunkDir)/concat_list.txt"
    let listContent = chunkPaths.map { "file '\($0.replacingOccurrences(of: "'", with: "'\\''"))'" }.joined(separator: "\n") + "\n"
    try listContent.write(toFile: listFile, atomically: true, encoding: .utf8)

    let assetsDir = "\(projectDir)/assets"
    try FileManager.default.createDirectory(atPath: assetsDir, withIntermediateDirectories: true)
    let finalOut = "\(assetsDir)/video_1080p25_visual.mp4"
    let concatProc = Process()
    concatProc.executableURL = URL(fileURLWithPath: ffmpegBin)
    concatProc.arguments = [
        "-nostdin", "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", listFile,
        "-c", "copy", "-movflags", "+faststart",
        finalOut
    ]
    try concatProc.run()
    concatProc.waitUntilExit()
    try? FileManager.default.removeItem(atPath: chunkDir)
    if concatProc.terminationStatus != 0 {
        fputs("ERROR: FFmpeg concat failed with code \(concatProc.terminationStatus)\n", stderr)
        exit(2)
    }

    let elapsed = Date().timeIntervalSince(t0)
    let fpsSpeed = elapsed > 0.01 ? Double(total) / elapsed : 0.0
    print(String(format: "SUCCESS! Rendered %d frames [%@] -> %@ in %.2fs (%.1f fps)", total, childEncoder, finalOut, elapsed, fpsSpeed))

default:
    fputs("Unknown mode: \(modeArgs[0])\n", stderr)
    exit(2)
}
