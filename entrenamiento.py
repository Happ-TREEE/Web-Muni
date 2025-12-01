import os
import numpy as np
import cv2
from keras_facenet import FaceNet
from sklearn.preprocessing import LabelEncoder
import tensorflow as tf
from tensorflow import keras
import pickle

# ==============================
# CONFIG
# ==============================
DATASET_PATH = r"D:\Programas\GIT HUB\Web Muni\dataset"
MODEL_DIR = "model_android"
TFLITE_MODEL = os.path.join(MODEL_DIR, "face_recognition.tflite")
LABELS_FILE = os.path.join(MODEL_DIR, "labels.txt")
IMG_SIZE = 160

os.makedirs(MODEL_DIR, exist_ok=True)

# ==============================
# 1. CARGAR IMÁGENES
# ==============================
def cargar_imagenes(dataset_path):
    imagenes = []
    etiquetas = []
    carpetas = [f for f in os.listdir(dataset_path) 
                if os.path.isdir(os.path.join(dataset_path, f))]
    
    print(f"\n📁 Personas encontradas: {carpetas}")
    
    for persona in carpetas:
        carpeta_path = os.path.join(dataset_path, persona)
        archivos = [f for f in os.listdir(carpeta_path) 
                   if f.lower().endswith((".jpg", ".png", ".jpeg"))]
        
        print(f"  👤 {persona}: {len(archivos)} fotos")
        
        for archivo in archivos:
            img_path = os.path.join(carpeta_path, archivo)
            img = cv2.imread(img_path)
            
            if img is None:
                continue
            
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            img = cv2.resize(img, (IMG_SIZE, IMG_SIZE))
            img = img.astype("float32") / 255.0
            
            imagenes.append(img)
            etiquetas.append(persona)
    
    return np.array(imagenes), np.array(etiquetas)

# ==============================
# 2. GENERAR EMBEDDINGS
# ==============================
def generar_embeddings(imagenes):
    print("\n🔄 Cargando FaceNet pre-entrenado...")
    embedder = FaceNet()
    
    print("🧠 Extrayendo características (embeddings 512D)...")
    embeddings = embedder.embeddings(imagenes)
    
    print(f"✔ Embeddings generados: {embeddings.shape}")
    return embeddings, embedder

# ==============================
# 3. CREAR MODELO COMPLETO PARA ANDROID
# ==============================
def crear_modelo_completo(embedder, embeddings, etiquetas):
    """
    Crea un modelo que combina FaceNet + Clasificador
    para usar directamente en Android
    """
    print("\n🔨 Creando modelo completo para Android...")
    
    # Codificar etiquetas
    le = LabelEncoder()
    y = le.fit_transform(etiquetas)
    num_clases = len(le.classes_)
    
    print(f"📊 Clases detectadas: {list(le.classes_)}")
    
    # Obtener el modelo base de FaceNet
    facenet_model = embedder.model
    
    # Crear capas de clasificación
    inputs = keras.Input(shape=(IMG_SIZE, IMG_SIZE, 3))
    
    # Pasar por FaceNet (genera embeddings)
    embeddings_output = facenet_model(inputs)
    
    # Capas de clasificación
    x = keras.layers.Dense(128, activation='relu')(embeddings_output)
    x = keras.layers.Dropout(0.3)(x)
    outputs = keras.layers.Dense(num_clases, activation='softmax')(x)
    
    # Modelo completo
    modelo = keras.Model(inputs=inputs, outputs=outputs)
    
    # Congelar FaceNet (ya está pre-entrenado)
    facenet_model.trainable = False
    
    # Compilar
    modelo.compile(
        optimizer='adam',
        loss='sparse_categorical_crossentropy',
        metrics=['accuracy']
    )
    
    print("\n📋 Arquitectura del modelo:")
    modelo.summary()
    
    return modelo, le, y

# ==============================
# 4. ENTRENAR SOLO LAS CAPAS FINALES
# ==============================
def entrenar_clasificador(modelo, imagenes, y):
    """
    Entrena solo las capas de clasificación
    FaceNet permanece congelado
    """
    print("\n🚀 Entrenando clasificador (solo capas finales)...")
    
    historia = modelo.fit(
        imagenes, y,
        epochs=20,
        batch_size=16,
        validation_split=0.2,
        verbose=1
    )
    
    print("✔ Entrenamiento completado")
    return modelo

# ==============================
# 5. CONVERTIR A TENSORFLOW LITE
# ==============================
def convertir_a_tflite(modelo):
    """
    Convierte el modelo completo a TFLite para Android
    """
    print("\n🔄 Convirtiendo a TensorFlow Lite...")
    
    converter = tf.lite.TFLiteConverter.from_keras_model(modelo)
    
    # Optimizaciones para móviles
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    
    # Convertir
    tflite_model = converter.convert()
    
    # Guardar
    with open(TFLITE_MODEL, 'wb') as f:
        f.write(tflite_model)
    
    tamaño_kb = len(tflite_model) / 1024
    print(f"✅ Modelo TFLite guardado: {TFLITE_MODEL}")
    print(f"📦 Tamaño: {tamaño_kb:.2f} KB")
    
    return tflite_model

# ==============================
# 6. GUARDAR ETIQUETAS
# ==============================
def guardar_etiquetas(label_encoder):
    """
    Guarda los nombres de las personas en un archivo de texto
    """
    with open(LABELS_FILE, 'w', encoding='utf-8') as f:
        for clase in label_encoder.classes_:
            f.write(f"{clase}\n")
    
    print(f"✅ Etiquetas guardadas: {LABELS_FILE}")

# ==============================
# MAIN
# ==============================
print("="*60)
print("🎯 ENTRENAMIENTO FACENET PARA ANDROID STUDIO")
print("="*60)

# 1. Cargar imágenes
imagenes, etiquetas = cargar_imagenes(DATASET_PATH)
print(f"\n📦 Total de imágenes: {len(imagenes)}")

if len(imagenes) == 0:
    print("❌ No se encontraron imágenes. Verifica la ruta del dataset.")
    exit()

# 2. Generar embeddings con FaceNet
embeddings, embedder = generar_embeddings(imagenes)

# 3. Crear modelo completo
modelo, label_encoder, y = crear_modelo_completo(embedder, embeddings, etiquetas)

# 4. Entrenar clasificador
modelo = entrenar_clasificador(modelo, imagenes, y)

# 5. Convertir a TFLite
tflite_model = convertir_a_tflite(modelo)

# 6. Guardar etiquetas
guardar_etiquetas(label_encoder)

# 7. Guardar también el modelo completo (opcional)
modelo.save(os.path.join(MODEL_DIR, "face_recognition_full.h5"))
print(f"✅ Modelo completo guardado: face_recognition_full.h5")

print("\n" + "="*60)
print("🎉 ¡PROCESO COMPLETADO!")
print("="*60)
print("\n📱 Archivos listos para Android Studio:")
print(f"   1. {TFLITE_MODEL}")
print(f"   2. {LABELS_FILE}")
print("\n📂 Copia estos archivos a: app/src/main/assets/")
print("="*60)