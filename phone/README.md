# Shikra for the phone

A Flutter app for Android and iOS. You see the jobs, answer questions, read the CV and the letter, and approve applications, in light or dark colours. The computer does the work: this app talks to Shikra on your PC and to nothing else.

## How the phone and the computer trust each other

1. In Shikra on the computer: **Settings, Your phone, Pair a phone**. It shows a QR code that holds the computer's address, a code that works once for ten minutes, and the fingerprint of the computer's certificate.
2. The app scans it (or you type address and code) and opens an encrypted connection. It accepts that one certificate and no other.
3. The phone proves that it knows the code without sending it, and gets a pass of its own. The pass lies in the phone's own safe (Android Keystore, iOS Keychain) and is left out of backups.
4. **Unpair** on either side makes the pass worthless.

Both must be on the same network. Many campus and office networks keep devices apart. Your phone's hotspot works then.

## Build

Flutter 3.44 or newer.

```
flutter pub get
flutter run                                  # on a connected phone or an emulator
flutter build apk --release --split-per-abi
```

A release is signed with `android/key.properties` when that file is there, else with the debug key. The file and the key stay out of the repository.

The iOS project is there, but nobody has built or run it yet: that needs a Mac.

## Test

```
flutter analyze
flutter test
```

`test/pages_test.dart` opens every page in three sizes, light and dark, with answers recorded from the demo. `test/link_test.dart` pairs with the real server on this computer. It uses the Python environment one folder up, or the one named in `SHIKRA_PYTHON`, and is skipped without either.
