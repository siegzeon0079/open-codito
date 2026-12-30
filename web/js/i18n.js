/** open-codito web viewer - i18n dictionaries and helper.
 *
 * Clean `en` / `es` strings for every `data-i18n` key declared in
 * index.html: privacy pill, layout/theme labels, demos label and
 * placeholder, dropzone text, export options, tab labels and the
 * footer disclaimer. `applyI18n(lang)` walks the live DOM, so it is
 * safe to call at boot and again on every language switch.
 *
 * Diagnostic/status messages stay English-only on purpose: the web
 * demos are ASCII English per project rules and the banner text is
 * developer-facing output. */

export const I18N = {
    en: {
        privacy: "100% local in your browser - files never leave your device",
        layoutClassic: "Classic",
        layoutCompact: "Compact",
        toggleTheme: "Toggle Theme",
        demosLabel: "DEMOS",
        demoPlaceholder: "Instant Demos...",
        dropTitle: "Drop a CODESYS file (.project, .xml, .pro, .exp, .zip), or click to select",
        exportPlaceholder: "Export...",
        exportProject: "project.json",
        exportXref: "xref.json",
        exportSvg: "current.svg",
        tabDiagrams: "Diagrams",
        tabSt: "ST Code",
        tabDecl: "Declarations",
        tabXref: "Cross-Reference",
        tabWarnings: "Warnings",
        footer:
            'open-co3 is a clean-room, pure-stdlib, read-only inspector: ' +
            'project code is parsed, never executed. "CODESYS" is a trademark of ' +
            "3S-Smart Software Solutions GmbH; this project is not affiliated with, " +
            "endorsed by, or sponsored by them.",
    },
    es: {
        privacy: "100% local en tu navegador - los archivos nunca salen de tu dispositivo",
        layoutClassic: "Clásico",
        layoutCompact: "Compacto",
        toggleTheme: "Cambiar tema",
        demosLabel: "DEMOS",
        demoPlaceholder: "Demos rápidas...",
        dropTitle:
            "Suelta un archivo CODESYS (.project, .xml, .pro, .exp, .zip), o haz clic para seleccionarlo",
        exportPlaceholder: "Exportar...",
        exportProject: "project.json",
        exportXref: "xref.json",
        exportSvg: "current.svg",
        tabDiagrams: "Diagramas",
        tabSt: "Código ST",
        tabDecl: "Declaraciones",
        tabXref: "Referencias",
        tabWarnings: "Avisos",
        footer:
            "open-co3 es un inspector clean-room de solo lectura, pura stdlib: " +
            'el código del proyecto se analiza, nunca se ejecuta. "CODESYS" es una marca de ' +
            "3S-Smart Software Solutions GmbH; este proyecto no está afiliado, respaldado " +
            "ni patrocinado por ellos.",
    },
};

/** Apply `lang` to every [data-i18n] element and set <html lang>. */
export function applyI18n(lang) {
    const dict = I18N[lang] || I18N.en;
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
        const key = node.getAttribute("data-i18n");
        if (Object.prototype.hasOwnProperty.call(dict, key)) {
            node.textContent = dict[key];
        }
    });
}
