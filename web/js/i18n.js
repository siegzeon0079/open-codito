/** open-codito web viewer - i18n dictionaries and helper. */

export const I18N = {
    en: {
        privacy: "100% Local in Your Browser (WebAssembly) — Files Never Leave Your Device",
        layoutClassic: "Classic",
        layoutCompact: "Compact",
        toggleTheme: "Toggle Theme",
        demosLabel: "DEMOS",
        demoPlaceholder: "Instant Demos...",
        dropTitle: "Drop a CODESYS file (.project, .xml, .pro, .exp, .zip), or click to select",
        exportPlaceholder: "Export...",
        exportDossier: "dossier.html",
        exportProject: "project.json",
        exportXref: "xref.json",
        exportSvg: "current.svg",
        exportPng: "current.png",
        exportAllSvgs: "all_svgs.zip",
        exportAllPngs: "all_pngs.zip",
        exportZip: "export.zip",
        filterPlaceholder: "Filter POUs, variables, symbols...",
        blockExplorer: "BLOCK EXPLORER",
        zoomReset: "Reset",
        tabPous: "POUs",
        tabGlobals: "Globals",
        tabDut: "Data Types",
        tabXref: "Cross-Reference",
        tabHardware: "Hardware",
        tabTasks: "Tasks",
        tabWarnings: "Warnings",
        viewDefault: "Default",
        viewAllLad: "All LAD",
        viewAllFbd: "All FBD",
        viewAllSt: "All ST",
        viewCfg: "Control Flow",
        viewFlow: "2D Flow",
        viewSfcIec: "SFC (IEC)",
        viewSfcCds: "SFC (CODESYS)",
        footer:
            "open-co3 is a clean-room, pure-stdlib, read-only inspector: " +
            'project code is parsed, never executed. "CODESYS" is a trademark of ' +
            "3S-Smart Software Solutions GmbH; this project is not affiliated with, " +
            "endorsed by, or sponsored by them.",
    },
    es: {
        privacy: "100 % local en tu navegador (WebAssembly) — Los archivos nunca salen de tu dispositivo",
        layoutClassic: "Clásico",
        layoutCompact: "Compacto",
        toggleTheme: "Cambiar tema",
        demosLabel: "DEMOS",
        demoPlaceholder: "Demos rápidas...",
        dropTitle:
            "Suelta un archivo CODESYS (.project, .xml, .pro, .exp, .zip), o haz clic para seleccionarlo",
        exportPlaceholder: "Exportar...",
        exportDossier: "dossier.html",
        exportProject: "project.json",
        exportXref: "xref.json",
        exportSvg: "current.svg",
        exportPng: "current.png",
        exportAllSvgs: "all_svgs.zip",
        exportAllPngs: "all_pngs.zip",
        exportZip: "export.zip",
        filterPlaceholder: "Filtrar POUs, variables, símbolos...",
        blockExplorer: "EXPLORADOR DE BLOQUES",
        zoomReset: "Restablecer",
        tabPous: "POUs",
        tabGlobals: "Globales",
        tabDut: "Tipos de Datos",
        tabXref: "Referencias",
        tabHardware: "Hardware",
        tabTasks: "Tareas",
        tabWarnings: "Avisos",
        viewDefault: "Predeterminado",
        viewAllLad: "Todo LAD",
        viewAllFbd: "Todo FBD",
        viewAllSt: "Todo ST",
        viewCfg: "Flujo de Control",
        viewFlow: "Flujo 2D",
        viewSfcIec: "SFC (IEC)",
        viewSfcCds: "SFC (CODESYS)",
        footer:
            "open-co3 es un inspector clean-room de solo lectura, pura stdlib: " +
            'el código del proyecto se analiza, nunca se ejecuta. "CODESYS" es una marca de ' +
            "3S-Smart Software Solutions GmbH; este proyecto no está afiliado, respaldado " +
            "ni patrocinado por ellos.",
    },
};

/** Apply `lang` to every [data-i18n] and [data-i18n-placeholder] element. */
export function applyI18n(lang) {
    const dict = I18N[lang] || I18N.en;
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
        const key = node.getAttribute("data-i18n");
        if (Object.prototype.hasOwnProperty.call(dict, key)) {
            node.textContent = dict[key];
        }
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
        const key = node.getAttribute("data-i18n-placeholder");
        if (Object.prototype.hasOwnProperty.call(dict, key)) {
            node.setAttribute("placeholder", dict[key]);
        }
    });
}
