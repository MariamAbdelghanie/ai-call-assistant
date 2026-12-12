import 'dart:async';
import 'dart:convert';

import '../models/call_summary.dart';
import 'http_adapter.dart';

/// `web_dialer.py` uzerindeki uc noktalarla konusur.
/// Harici HTTP paketi kullanmaz; platforma gore HttpAdapter secilir.
///
///   GET  /logs              -> cagri kayitlari
///   POST /logs/returned     -> {call_id, called_back}
///   POST /logs/delete       -> {call_id}
///   GET  /api/config        -> asistan ayarlari
///   POST /api/config        -> ayar guncelleme
class ApiClient {
  ApiClient({Duration timeout = const Duration(seconds: 8)})
      : _http = HttpAdapter(timeout: timeout);

  final HttpAdapter _http;

  /// Sunucudaki API_TOKEN ile ayni olmalidir. Bos birakilirsa baslik
  /// gonderilmez; sunucu da korumasizsa istekler yine calisir.
  String token = '';

  /// Oturum acan kullanicinin Firebase kimlik belirtecini uretir.
  ///
  /// Sunucu bu belirtecten kullanicinin kim oldugunu cikarir ve yalnizca
  /// ona ait kayitlari dondurur. Saglanmazsa yalnizca API_TOKEN gonderilir
  /// ve sunucu istegi yonetim erisimi olarak degerlendirir.
  Future<String> Function()? idTokenProvider;

  Uri _uri(String baseUrl, String path) {
    final normalized = baseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    final withScheme =
        normalized.startsWith('http') ? normalized : 'https://$normalized';
    return Uri.parse('$withScheme$path');
  }

  Future<String> _send(
    Uri uri, {
    String method = 'GET',
    Map<String, dynamic>? body,
  }) async {
    final headers = <String, String>{};
    // Kimlik belirteci varsa oncelik onundur: sunucu kullaniciyi bundan
    // tanir. API_TOKEN yalnizca sunucuya ulasma izni saglar.
    final idToken = await idTokenProvider?.call() ?? '';
    if (idToken.isNotEmpty) {
      headers['Authorization'] = 'Bearer $idToken';
    } else if (token.isNotEmpty) {
      headers['X-API-Token'] = token;
    }
    return _http.send(
      uri,
      method: method,
      body: body,
      headers: headers.isEmpty ? null : headers,
    );
  }

  Future<List<CallSummary>> fetchCalls(String baseUrl) async {
    final text = await _send(_uri(baseUrl, '/logs'));
    final decoded = jsonDecode(text);
    if (decoded is! List) return const <CallSummary>[];
    final items = decoded
        .whereType<Map<String, dynamic>>()
        .map(CallSummary.fromJson)
        .toList();
    items.sort((a, b) {
      final left = a.timestamp;
      final right = b.timestamp;
      if (left == null && right == null) return 0;
      if (left == null) return 1;
      if (right == null) return -1;
      return right.compareTo(left);
    });
    return items;
  }

  Future<void> markCalledBack(
    String baseUrl,
    String callId, {
    required bool calledBack,
  }) async {
    await _send(
      _uri(baseUrl, '/logs/returned'),
      method: 'POST',
      body: {'call_id': callId, 'called_back': calledBack},
    );
  }

  Future<void> deleteCall(String baseUrl, String callId) async {
    await _send(
      _uri(baseUrl, '/logs/delete'),
      method: 'POST',
      body: {'call_id': callId},
    );
  }

  Future<AssistantConfig> fetchConfig(String baseUrl) async {
    final text = await _send(_uri(baseUrl, '/api/config'));
    final decoded = jsonDecode(text);
    if (decoded is! Map<String, dynamic>) return AssistantConfig.fallback;
    return AssistantConfig.fromJson(decoded);
  }

  Future<void> saveConfig(String baseUrl, AssistantConfig config) async {
    await _send(
      _uri(baseUrl, '/api/config'),
      method: 'POST',
      body: config.toJson(),
    );
  }

  void dispose() => _http.close();
}
