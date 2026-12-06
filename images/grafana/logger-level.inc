// Level implements logger.Logger. OpenFGA uses it to skip work that only feeds
// Info or Debug logs; level filtering happens in the wrapped Grafana logger.
func (l *ZanzanaLogger) Level() zapcore.Level {
	return zapcore.InfoLevel
}
