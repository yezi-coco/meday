import CoreText
import SwiftUI
import UIKit

enum AppFont {
    private static let lock = NSLock()
    private static var registered = false
    private static var fontCache: [String: Font] = [:]
    private static var cascadeCache: [String: [CTFontDescriptor]] = [:]

    static func registerBundledFonts() {
        lock.lock()
        guard !registered else {
            lock.unlock()
            return
        }
        registered = true
        lock.unlock()

        let names = [
            "Allo-Thin", "Allo-ExtraLight", "Allo-Light",
            "Allo-Regular", "Allo-Medium", "Allo-SemiBold",
            "Allo-Bold", "Allo-ExtraBold", "Allo-Black",
        ]
        for name in names {
            if let url = Bundle.main.url(forResource: name, withExtension: "otf", subdirectory: "Fonts")
                ?? Bundle.main.url(forResource: name, withExtension: "otf") {
                CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
            }
        }
    }

    private static func alloName(for weight: Font.Weight) -> String {
        switch weight {
        case .black: return "Allo-Black"
        case .heavy: return "Allo-ExtraBold"
        case .bold: return "Allo-Bold"
        case .semibold: return "Allo-SemiBold"
        case .medium: return "Allo-Medium"
        case .light: return "Allo-Light"
        case .thin: return "Allo-Thin"
        case .ultraLight: return "Allo-ExtraLight"
        default: return "Allo-Regular"
        }
    }

    private static func cjkName(for weight: Font.Weight) -> String {
        switch weight {
        case .black, .heavy, .bold, .semibold: return "PingFangSC-Semibold"
        case .medium: return "PingFangSC-Medium"
        case .light: return "PingFangSC-Light"
        default: return "PingFangSC-Regular"
        }
    }

    static func make(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
        let name = alloName(for: weight)
        let key = "\(name)_\(size)"

        lock.lock()
        if let cached = fontCache[key] {
            lock.unlock()
            return cached
        }
        lock.unlock()

        guard let allo = UIFont(name: name, size: size) else {
            return .system(size: size, weight: weight)
        }

        let cjk = cjkName(for: weight)
        let cascadeKey = "\(name)|\(cjk)"

        lock.lock()
        var cascade = cascadeCache[cascadeKey]
        lock.unlock()

        if cascade == nil {
            var list: [CTFontDescriptor] = [
                CTFontDescriptorCreateWithAttributes([kCTFontNameAttribute: cjk as CFString] as CFDictionary)
            ]
            let ct = CTFontCreateWithName(name as CFString, size, nil)
            if let defaults = CTFontCopyDefaultCascadeListForLanguages(ct, nil) as? [CTFontDescriptor] {
                list.append(contentsOf: defaults)
            }
            lock.lock()
            cascadeCache[cascadeKey] = list
            lock.unlock()
            cascade = list
        }

        let desc = allo.fontDescriptor.addingAttributes([.cascadeList: cascade ?? []])
        let font = Font(UIFont(descriptor: desc, size: size))

        lock.lock()
        fontCache[key] = font
        lock.unlock()
        return font
    }
}

extension Font {
    static func app(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
        AppFont.make(size, weight: weight)
    }

    static func num(_ size: CGFloat, weight: Font.Weight = .semibold) -> Font {
        AppFont.make(size, weight: weight)
    }
}
