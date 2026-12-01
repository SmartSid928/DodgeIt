import 'dart:convert';
import 'package:http/http.dart' as http;

class ApiService {
  // Laptop's Wi-Fi IPv4 address
  static const String baseUrl = 'http://192.168.0.104:8000';

  // Submit a road report to FastAPI
  static Future<Map<String, dynamic>> submitReport({
    required String category,
    required String severity,
    required double latitude,
    required double longitude,
    required String description,
    required String imagePath,
  }) async {
    final uri = Uri.parse('$baseUrl/api/reports');

    final request = http.MultipartRequest('POST', uri);

    request.fields['category'] = category;
    request.fields['severity'] = severity;
    request.fields['latitude'] = latitude.toString();
    request.fields['longitude'] = longitude.toString();
    request.fields['description'] = description;

    request.files.add(
      await http.MultipartFile.fromPath(
        'image',
        imagePath,
      ),
    );

    final streamedResponse = await request.send().timeout(
      const Duration(seconds: 60),
    );

    final response = await http.Response.fromStream(streamedResponse);

    final responseData = jsonDecode(response.body);

    if (response.statusCode == 201) {
      return responseData as Map<String, dynamic>;
    }

    throw Exception(
      responseData is Map
          ? responseData['detail'] ?? 'Failed to submit report.'
          : 'Failed to submit report.',
    );
  }
}
