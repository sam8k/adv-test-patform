from PIL import Image
import numpy as np
rng = np.random.default_rng(42)
img = np.zeros((224, 224, 3), dtype=np.uint8)
for i in range(224):
    for j in range(224):
        img[i, j, 0] = int(255 * i / 224)
        img[i, j, 1] = int(200 * j / 224)
        img[i, j, 2] = 100
img = np.clip(img.astype(np.int16) + rng.integers(-20, 20, img.shape), 0, 255).astype(np.uint8)
Image.fromarray(img).save('c:/Users/saura/Documents/AI-Pentest/PentestAIML/ART/adv-test-platform/test-data/test_image.png')
print('Created test_image.png 224x224')
