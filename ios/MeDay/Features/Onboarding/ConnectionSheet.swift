import SwiftUI

struct ConnectionSheet: View {
    @EnvironmentObject var store: SyncStore
    @Environment(\.dismiss) private var dismiss
    let isOnboarding: Bool

    @State private var serverURL: String = ""
    @State private var token: String = ""
    @State private var isTesting = false
    @State private var statusText: String?
    @State private var isError = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Tailscale 私有 HTTPS 地址")
                            .font(.app(12, weight: .medium))
                            .foregroundColor(Palette.textSecondary)
                        TextField("https://macmini.tailnet.ts.net", text: $serverURL)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        Text("APP_TOKEN（只读 + 触发同步）")
                            .font(.app(12, weight: .medium))
                            .foregroundColor(Palette.textSecondary)
                        SecureField("meday_app_...", text: $token)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                    }
                } header: {
                    Text("后端连接")
                } footer: {
                    Text("请确保手机已开启 Tailscale 并与后端宿主机处于同一 Tailnet。Token 仅安全存储于本机 Keychain。")
                }

                if let statusText {
                    Section {
                        Text(statusText)
                            .font(.app(13, weight: .medium))
                            .foregroundColor(isError ? Palette.redDeep : Palette.greenDeep)
                    }
                }

                Section {
                    Button {
                        Task { await testAndSave() }
                    } label: {
                        HStack {
                            Spacer()
                            if isTesting {
                                ProgressView()
                            } else {
                                Text("测试并保存连接")
                                    .font(.app(15, weight: .semibold))
                            }
                            Spacer()
                        }
                    }
                    .disabled(isTesting || serverURL.trimmingCharacters(in: .whitespaces).isEmpty || token.trimmingCharacters(in: .whitespaces).isEmpty)
                }
            }
            .navigationTitle(isOnboarding ? "连接 MeDay" : "后端服务连接")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                if !isOnboarding {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("取消") { dismiss() }
                    }
                }
            }
            .onAppear {
                serverURL = AuthStore.loadServerURL()
                token = AuthStore.loadToken()
            }
        }
        .interactiveDismissDisabled(isOnboarding)
    }

    private func testAndSave() async {
        isTesting = true
        statusText = nil
        isError = false
        defer { isTesting = false }
        do {
            let ms = try await store.testAndSaveConnection(serverURL: serverURL, token: token)
            statusText = "连接成功 · \(ms)ms"
            try? await Task.sleep(nanoseconds: 400_000_000)
            dismiss()
        } catch {
            isError = true
            statusText = error.localizedDescription
        }
    }
}
