
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
import time

# Configurar Chrome
opciones = Options()
opciones.add_argument("--start-maximized")

# Abrir navegador
driver = webdriver.Chrome(options=opciones)

try:
    # Abrir una página de pruebas
    driver.get("https://www.selenium.dev/selenium/web/web-form.html")

    print("Título de la página:", driver.title)

    # Localizar el campo de texto
    campo = driver.find_element(By.NAME, "my-text")

    # Escribir información
    campo.send_keys("Prueba automatizada de software")

    # Capturar el texto antes de enviar
    print("Texto ingresado:", campo.get_attribute("value"))

    # Enviar formulario
    boton = driver.find_element(By.CSS_SELECTOR, "button")
    boton.click()

    # Esperar a que cargue el resultado
    time.sleep(2)

    # Verificar resultado
    resultado = driver.find_element(By.ID, "message").text

    assert resultado == "Received!", "El resultado no fue el esperado"

    print("RESULTADO: PRUEBA EXITOSA")
    print("Mensaje recibido:", resultado)

finally:
    driver.quit()
