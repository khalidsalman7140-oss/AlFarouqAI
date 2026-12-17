# Publishing to PyPI (owner only) / النشر على PyPI (للمالك فقط)

**EN.** Nothing in this repository publishes automatically. The release 0.3.0a3 is built and checked; uploading is a one-way action that only you should trigger.
**AR.** لا شيء في هذا المستودع ينشر تلقائياً. الإصدار 0.3.0a3 مبني ومفحوص؛ والرفع إجراء لا رجعة فيه لا يطلقه إلا أنت.

## Steps / الخطوات

1. **Token.** PyPI → Account settings → API tokens → create a token (scope: the `alfarouqai` project once it exists; the first upload of a *version* of an existing project can use a project-scoped token). Never paste it into chat, files or git.
   **الرمز.** أنشئ رمز API من حسابك في PyPI (بنطاق مشروع `alfarouqai`). لا تلصقه في محادثة أو ملف أو git.
2. **Rehearse on TestPyPI** (separate account/token at test.pypi.org):
   ```bash
   export TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-...   # your token, in your shell only
   python -m pip install build twine
   python scripts/publish_pypi.py                                              # dry run: build + twine check + metadata checks
   python scripts/publish_pypi.py --repository testpypi --upload --owner-approved
   python -m venv /tmp/t && /tmp/t/bin/pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ "alfarouqai[all]==0.3.0a3"
   ```
3. **Release.** `python scripts/publish_pypi.py --repository pypi --upload --owner-approved`, then in a clean virtual environment: `pip install "alfarouqai[all]==0.3.0a3"` and `alfarouq --version` (must print 0.3.0a3).
4. **Tag.** `git tag v0.3.0a3 && git push origin v0.3.0a3` after merging the Pull Request.

**EN.** The script refuses to upload without `--owner-approved`, refuses if that version already exists on the target index (PyPI never allows re-uploading a version), checks that `pyproject.toml` and `alfarouqai.__version__` agree (the 0.3.0a2 upload failed this), that the wheel declares the `all` extra, and that the private owner guide is not packaged. It is a pre-release (`a3`), so `pip install alfarouqai` will not pick it without `--pre` or an exact version.
**AR.** يرفض السكربت الرفع دون `--owner-approved`، ويرفض إن كان الإصدار موجوداً على الفهرس (لا يسمح PyPI بإعادة رفع إصدار)، ويتحقق من اتفاق `pyproject.toml` مع `alfarouqai.__version__` (فشل في 0.3.0a2)، ومن أن العجلة تعلن إضافة `all`، ومن عدم تضمين دليل المالك الخاص. الإصدار تجريبي (`a3`) فلن يختاره `pip install alfarouqai` دون `--pre` أو إصدار محدد.

## Optional: Trusted Publishing from GitHub Actions / اختياري: النشر الموثوق

**EN.** Instead of a long-lived token you can register this repository as a Trusted Publisher on PyPI (project → Publishing) and use the official `pypa/gh-action-pypi-publish` action in a workflow triggered by a GitHub Release. Not enabled here; it needs your PyPI and GitHub settings.
**AR.** بدل الرمز طويل العمر يمكنك تسجيل المستودع كناشر موثوق في PyPI واستخدام إجراء `pypa/gh-action-pypi-publish` في سير عمل يُطلقه إصدار GitHub. غير مفعّل هنا لأنه يحتاج إعداداتك في PyPI وGitHub.
