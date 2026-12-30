# Збірка AAB (release) — лише на ПК

ЗАПОВНИТИ: перевір шляхи під свій проєкт.

```
gradlew bundleRelease
```

Готовий файл: `app/build/outputs/bundle/release/app-release.aab`.

Підпис — лише на ПК. Ключ (`*.jks`, `*.keystore`) і паролі НЕ кладуться в репозиторій.
У `app/build.gradle(.kts)` паролі беруться зі змінних середовища, напр.:

```
signingConfigs { release {
    storeFile file(System.getenv("DANTE_UPLOAD_KEYSTORE") ?: "missing.jks")
    storePassword System.getenv("DANTE_UPLOAD_STORE_PASSWORD")
    keyAlias System.getenv("DANTE_UPLOAD_KEY_ALIAS")
    keyPassword System.getenv("DANTE_UPLOAD_KEY_PASSWORD")
} }
```
