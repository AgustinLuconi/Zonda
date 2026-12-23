import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../models.dart';
import 'signature_pad.dart';

/// Saca una foto con la cámara. En las pruebas se reemplaza.
typedef PhotoTaker = Future<Uint8List?> Function();

Future<Uint8List?> takePhotoWithCamera() async {
  final file = await ImagePicker().pickImage(
    source: ImageSource.camera,
    maxWidth: 1600,
    maxHeight: 1600,
    imageQuality: 75,
  );
  return file?.readAsBytes();
}

class DeliveryProof {
  const DeliveryProof({this.receivedBy, this.photo, this.signature});

  final String? receivedBy;
  final Uint8List? photo;
  final Uint8List? signature;
}

/// Pantalla para marcar una entrega: quién recibió, foto y firma. Todo es opcional.
class DeliverScreen extends StatefulWidget {
  const DeliverScreen({super.key, required this.stop, this.takePhoto = takePhotoWithCamera});

  final DriverStop stop;
  final PhotoTaker takePhoto;

  @override
  State<DeliverScreen> createState() => _DeliverScreenState();
}

class _DeliverScreenState extends State<DeliverScreen> {
  final _receivedBy = TextEditingController();
  final _signature = SignatureController();
  final _padKey = GlobalKey();
  Uint8List? _photo;
  bool _saving = false;
  String? _photoError;

  @override
  void dispose() {
    _receivedBy.dispose();
    _signature.dispose();
    super.dispose();
  }

  Future<void> _takePhoto() async {
    try {
      final photo = await widget.takePhoto();
      if (photo != null && mounted) setState(() => _photo = photo);
    } on Object {
      if (mounted) setState(() => _photoError = 'No se pudo abrir la cámara.');
    }
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    final box = _padKey.currentContext?.findRenderObject() as RenderBox?;
    final signature = box == null ? null : await _signature.toPng(box.size);
    if (!mounted) return;
    final name = _receivedBy.text.trim();
    Navigator.of(context).pop(
      DeliveryProof(
        receivedBy: name.isEmpty ? null : name,
        photo: _photo,
        signature: signature,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final stop = widget.stop;
    return Scaffold(
      appBar: AppBar(title: Text('Entregar ${stop.reference}')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(stop.recipientName, style: Theme.of(context).textTheme.titleMedium),
          Text(stop.address),
          const SizedBox(height: 16),
          TextField(
            key: const Key('received-by'),
            controller: _receivedBy,
            textCapitalization: TextCapitalization.words,
            decoration: const InputDecoration(
              labelText: '¿Quién recibió?',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              OutlinedButton.icon(
                onPressed: _takePhoto,
                icon: const Icon(Icons.photo_camera),
                label: Text(_photo == null ? 'Sacar foto' : 'Sacar otra'),
              ),
              const SizedBox(width: 12),
              if (_photo != null)
                ClipRRect(
                  borderRadius: BorderRadius.circular(6),
                  child: Image.memory(_photo!, height: 64, width: 64, fit: BoxFit.cover),
                ),
            ],
          ),
          if (_photoError != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                _photoError!,
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            ),
          const SizedBox(height: 16),
          Row(
            children: [
              const Expanded(child: Text('Firma')),
              TextButton(onPressed: _signature.clear, child: const Text('Borrar firma')),
            ],
          ),
          SignaturePad(key: _padKey, controller: _signature),
          const SizedBox(height: 24),
          FilledButton.icon(
            onPressed: _saving ? null : _save,
            icon: const Icon(Icons.check),
            label: const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Text('Marcar entregado'),
            ),
          ),
        ],
      ),
    );
  }
}
