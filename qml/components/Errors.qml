pragma Singleton
import QtQuick

QtObject {
    // Append a short provider/technical reason on a second line (full text is in the log file).
    function withDetail(text, detail) {
        if (!detail) return text
        const d = String(detail).split("\n")[0]
        return text + "\n" + (d.length > 160 ? d.slice(0, 157) + "…" : d)
    }

    function message(code, detail) {
        switch (code) {
        case "invalid_nickname": return qsTr("Nickname must be 3–32 characters: letters, digits, '.', '_' or '-'.")
        case "invalid_email": return qsTr("Please enter a valid email address.")
        case "weak_password": return qsTr("Password must be at least 8 characters long.")
        case "nickname_taken": return qsTr("This nickname is already taken.")
        case "email_taken": return qsTr("An account with this email already exists.")
        case "invalid_credentials": return qsTr("Wrong login or password.")
        case "password_mismatch": return qsTr("Passwords do not match.")
        case "google_not_configured": return qsTr("Google sign-in is not configured: add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env")
        case "google_cancelled": return qsTr("Google sign-in was cancelled.")
        case "google_timeout": return qsTr("Google sign-in timed out. Please try again.")
        case "google_email_unverified": return qsTr("Your Google account email is not verified.")
        case "google_already_linked": return qsTr("This Google account is already linked to another BrainFeeder account.")
        case "unlink_needs_password": return qsTr("This account has no password, so Google cannot be unlinked.")
        case "google_failed": return detail ? qsTr("Google sign-in failed: %1").arg(detail) : qsTr("Google sign-in failed. Please try again.")
        case "db_error": return qsTr("Database error. Is the Docker container running?")
        case "guest_unavailable": return qsTr("Could not open the local guest profile.")
        case "server_unreachable": return withDetail(qsTr("No connection to the server. Check the address and your internet connection."), detail)
        case "server_error": return withDetail(qsTr("The server returned an error. Try again later."), detail)
        case "unauthorized": return qsTr("Your session has expired. Please sign in again.")
        case "bad_input": return withDetail(qsTr("The server did not accept the data."), detail)
        case "too_large": return qsTr("The file is too large (limit: %1).").arg(detail)
        case "confirmation_mismatch": return qsTr("The confirmation does not match.")
        case "keyring_error": return qsTr("Could not access the system credential store.")
        case "no_api_key": return qsTr("Add an API key for %1 on the Agent page.").arg(detail || qsTr("this provider"))
        case "no_model": return qsTr("Choose a model on the Agent page.")
        case "auth": return qsTr("The API key was rejected by the provider.")
        case "local_not_running": return qsTr("Local model is unavailable: start Ollama or turn on the server in LM Studio (Developer → Start server).")
        case "no_credits": return qsTr("Not enough credits on the provider's API balance. Top it up in the provider's Billing settings (API access is paid separately from Claude/ChatGPT subscriptions) or choose a model with a free tier, e.g. Gemini.")
        case "rate_limit": return withDetail(qsTr("Rate limit or quota exceeded. Try again later."), detail)
        case "model_not_found": return qsTr("Model not found. Check the model name on the Agent page.")
        case "bad_request": return qsTr("The provider rejected the request: %1").arg(detail)
        case "connection": return withDetail(qsTr("Network error: the connection to the provider was interrupted. Try again or choose the “Fast” mode."), detail)
        case "server": return withDetail(qsTr("The provider is temporarily unavailable. Try again later."), detail)
        case "refusal": return qsTr("The model declined to answer this request.")
        case "unsupported_type": return qsTr("Unsupported file type: %1").arg(detail)
        case "unreadable_file": return qsTr("Could not read the file: %1").arg(detail)
        case "empty_text": return qsTr("No text found in %1 (a scanned PDF needs OCR).").arg(detail)
        case "empty_skill": return qsTr("Skill text cannot be empty.")
        case "bad_package": return qsTr("The simulation can't be saved: %1").arg(detail)
        case "too_many_simulations": return qsTr("You already have %1 simulations. Delete the ones you don't need.").arg(detail)
        case "no_microphone": return qsTr("No microphone found. Connect one and try again.")
        case "microphone_failed": return qsTr("The microphone does not work. Check that it is connected and that apps are allowed to use it in the system settings.")
        case "nothing_heard": return qsTr("No speech was heard. Check the microphone and try again.")
        case "no_voice_key": return qsTr("Dictation needs an OpenAI or Google Gemini key. Add one on the Agent page.")
        case "no_voices": return qsTr("The system has no voices for reading aloud.")
        case "nothing_to_read": return qsTr("There is no text to read here.")
        case "not_found": return qsTr("Item not found.")
        default: return detail ? qsTr("Error: %1").arg(detail) : qsTr("Something went wrong.")
        }
    }
}
