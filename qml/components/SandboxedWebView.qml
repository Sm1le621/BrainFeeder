import QtQuick
import QtWebEngine

// Web content we don't trust (simulations). Network, files and the app's bridges are closed off in
// bridge/web_sandbox.py; this view also refuses windows, dialogs, permissions, downloads and any
// navigation away from the page's own bfsim:// host. Set `page` to a URL from WebSandbox.mount().
WebEngineView {
    id: view
    property url page
    signal consoleMessage(int level, string message, int line, string source)

    profile: webSandbox.profile
    url: page
    backgroundColor: Theme.contentTint

    settings.javascriptCanOpenWindows: false
    settings.javascriptCanAccessClipboard: false
    settings.javascriptCanPaste: false
    settings.localContentCanAccessRemoteUrls: false
    settings.localContentCanAccessFileUrls: false
    settings.allowRunningInsecureContent: false
    settings.pluginsEnabled: false
    settings.pdfViewerEnabled: false
    settings.screenCaptureEnabled: false
    settings.fullScreenSupportEnabled: false
    settings.dnsPrefetchEnabled: false
    settings.hyperlinkAuditingEnabled: false
    settings.navigateOnDropEnabled: false
    settings.autoLoadIconsForPage: false
    settings.webRTCPublicInterfacesOnly: true
    settings.focusOnNavigationEnabled: false

    onNavigationRequested: request => {
        if (!webSandbox.isAllowedNavigation(request.url, view.page))
            request.reject()
    }
    onJavaScriptConsoleMessage: (level, message, line, source) => view.consoleMessage(level, message, line, source)

    // Requests the page may make, all refused. A new-window request that nobody opens is dropped.
    onNewWindowRequested: request => {}
    onPermissionRequested: permission => permission.deny()
    onFullScreenRequested: request => request.reject()
    onRegisterProtocolHandlerRequested: request => request.reject()
    onFileSystemAccessRequested: request => request.reject()
    onDesktopMediaRequested: request => request.cancel()
    onWebAuthUxRequested: request => request.cancel()
    onSelectClientCertificate: selection => selection.selectNone()
    onFileDialogRequested: request => { request.accepted = true; request.dialogReject() }
    onColorDialogRequested: request => { request.accepted = true; request.dialogReject() }
    onAuthenticationDialogRequested: request => { request.accepted = true; request.dialogReject() }
    onJavaScriptDialogRequested: request => { request.accepted = true; request.dialogReject() }
    onContextMenuRequested: request => request.accepted = true  // no "Save page" / "View source"
}
