// Read-only demonstration for a board with A0. Values are raw ADC counts.
void setup() { Serial.begin(115200); }
void loop() {
  Serial.print(F("[{\"id\":\"analog0\",\"value\":"));
  Serial.print(analogRead(A0));
  Serial.println(F(",\"unit\":\"counts\",\"bus\":\"ADC A0\"}]"));
  delay(1000);
}
