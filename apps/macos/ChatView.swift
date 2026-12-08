import SwiftUI

struct ConversationTurn: Identifiable {
    let id = UUID()
    let exchange: ChatExchange
    let filename: String?
    let truncated: Bool
}

@MainActor
final class ChatSession: ObservableObject {
    @Published var prompt = ""
    @Published var attachment: Attachment?
    @Published var error: String?
    @Published private(set) var turns: [ConversationTurn] = []
    @Published private(set) var busy = false
    @Published private(set) var ticket: String?
    private var work: Task<Void, Never>?
    var question: String { prompt.trimmingCharacters(in: .whitespacesAndNewlines) }

    func send(_ api: StudioAPI) {
        guard !busy, ticket == nil, !question.isEmpty else { return }
        let request = ChatRequest(prompt: question, imageBase64: attachment?.base64, history: turns.map(\.exchange))
        busy = true
        error = nil
        work = Task {
            do {
                let id = try await api.ask(request)
                try Task.checkCancellation()
                ticket = id
                await poll(id, api)
            } catch { if !Task.isCancelled { self.error = error.localizedDescription; busy = false } }
        }
    }

    func checkStatus(_ api: StudioAPI) {
        guard let ticket, !busy else { return }
        busy = true
        error = nil
        work = Task { await poll(ticket, api) }
    }

    private func poll(_ id: String, _ api: StudioAPI) async {
        do {
            while !Task.isCancelled {
                let result = try await api.reply(id)
                try Task.checkCancellation()
                switch result.status {
                case .pending: try await Task.sleep(for: .seconds(3))
                case .completed:
                    guard let text = result.text, !text.isEmpty else { throw StudioError("Empty chat reply.") }
                    turns.append(ConversationTurn(exchange: ChatExchange(prompt: question, imageBase64: attachment?.base64,
                                                                          answer: text), filename: attachment?.name,
                                                  truncated: result.truncated))
                    prompt = ""; attachment = nil; ticket = nil; busy = false
                    return
                case .failed:
                    self.error = result.error ?? "Chat failed."
                    ticket = nil; busy = false
                    return
                }
            }
        } catch { if !Task.isCancelled { self.error = error.localizedDescription; busy = false } }
    }

    func reset() {
        work?.cancel()
        turns = []; prompt = ""; attachment = nil; ticket = nil; busy = false; error = nil
    }
}

private struct Bubble: View {
    let isUser: Bool
    let text: String
    var filename: String?
    var body: some View {
        HStack {
            if isUser { Spacer(minLength: 60) }
            VStack(alignment: isUser ? .trailing : .leading, spacing: 5) {
                Text(isUser ? "You" : "Qwen").font(.caption.bold())
                    .foregroundStyle(isUser ? Color.studioOlive : .secondary)
                VStack(alignment: .leading, spacing: 6) {
                    Text(text).font(.system(size: 15)).lineSpacing(3).textSelection(.enabled)
                    if let filename { Label(filename, systemImage: "paperclip").font(.caption) }
                }.padding(12).background(isUser ? Color.studioAccent.opacity(0.23) : .studioPanel,
                                          in: RoundedRectangle(cornerRadius: 12))
            }
            if !isUser { Spacer(minLength: 60) }
        }
    }
}

struct ChatView: View {
    let api: StudioAPI
    @ObservedObject var session: ChatSession
    private var empty: Bool { session.turns.isEmpty && !session.busy && session.ticket == nil }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            if empty {
                Spacer()
                Text("What’s on your mind?")
                    .font(.system(size: 38, weight: .medium, design: .rounded)).tracking(-1.3)
                    .padding(.bottom, 4)
            } else {
                ScrollViewReader { scroll in
                    ScrollView {
                        LazyVStack(spacing: 20) {
                            ForEach(session.turns) { turn in
                                Bubble(isUser: true, text: turn.exchange.prompt, filename: turn.filename)
                                Bubble(isUser: false, text: turn.exchange.answer)
                                if turn.truncated { Text("This reply reached its output limit.").foregroundStyle(Color.studioWarning) }
                            }
                            if session.busy || session.ticket != nil {
                                Bubble(isUser: true, text: session.question, filename: session.attachment?.name)
                            }
                            if session.busy { ProgressView("Waiting for Qwen…").controlSize(.small) }
                            Color.clear.frame(height: 1).id("bottom")
                        }.padding(.vertical, 20)
                    }
                    .onAppear { scroll.scrollTo("bottom", anchor: .bottom) }
                    .onChange(of: session.turns.count) { _ in scroll.scrollTo("bottom", anchor: .bottom) }
                    .onChange(of: session.busy) { _ in scroll.scrollTo("bottom", anchor: .bottom) }
                }
            }
            if let error = session.error {
                HStack {
                    Text(error).foregroundStyle(Color.studioWarning)
                    if session.ticket != nil { Button("Check status") { session.checkStatus(api) } }
                }
            }
            VStack(alignment: .leading, spacing: 16) {
                TextField("Message Qwen…", text: $session.prompt, axis: .vertical)
                    .font(.system(size: 16)).lineLimit(2...6).textFieldStyle(.plain).disabled(session.busy || session.ticket != nil)
                HStack {
                    AttachmentPicker(label: "Attach image", attachment: $session.attachment, error: $session.error)
                        .disabled(session.busy || session.ticket != nil)
                    Spacer()
                    Button { session.send(api) } label: { Image(systemName: "arrow.up").font(.headline).frame(width: 23, height: 24) }
                        .accessibilityLabel("Send message").help("Send message (⌘Return)").keyboardShortcut(.return, modifiers: .command)
                        .buttonStyle(.borderedProminent).disabled(session.question.isEmpty || session.busy || session.ticket != nil)
                }
            }.padding(16).background(Color.studioPanel, in: RoundedRectangle(cornerRadius: 16))
                .overlay { RoundedRectangle(cornerRadius: 16).strokeBorder(Color.studioBorder).allowsHitTesting(false) }
            if empty { Spacer() }
        }.frame(maxWidth: 700).padding(.horizontal, 26).padding(.bottom, 22)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}
