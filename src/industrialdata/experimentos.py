
"""A7: completar la misma agregación en ambos motores. Leer docs/EXPERIMENTOS.md."""


def pandas_agregar(df):
    """Solo power; agrupar por machine_id y hora UTC.
    Devolver DataFrame: machine_id, hour (YYYY-MM-DD HH:00:00), mean_power, n.
    n cuenta observaciones. Ordenar machine_id/hour y reiniciar índice.
    """

    import pandas as pd

    # Trabajar sobre una copia para no modificar el DataFrame original.
    datos = df.copy()

    # 1. Filtrar únicamente las observaciones de potencia.
    datos = datos[datos["variable"] == "power"].copy()

    # 2. Convertir las fechas a UTC.
    datos["timestamp_utc"] = pd.to_datetime(
        datos["timestamp_utc"],
        utc=True
    )

    # 3. Obtener la hora UTC, eliminando minutos, segundos y microsegundos.
    datos["hour"] = datos["timestamp_utc"].dt.floor("h")

    # 4. Agrupar por máquina y hora.
    resultado = (
        datos.groupby(["machine_id", "hour"], as_index=False)
        .agg(
            mean_power=("value", "mean"),
            n=("value", "size")
        )
    )

    # 5. Formatear la hora como YYYY-MM-DD HH:00:00.
    resultado["hour"] = resultado["hour"].dt.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # 6. Ordenar por máquina y hora y reiniciar el índice.
    resultado = (
        resultado[
            ["machine_id", "hour", "mean_power", "n"]
        ]
        .sort_values(
            ["machine_id", "hour"]
        )
        .reset_index(drop=True)
    )

    return resultado


def spark_agregar(df):
    """Mismo contrato que pandas_agregar. Recibe Spark DataFrame, devuelve pandas.
    Usar operaciones Spark antes de recoger la agregación con toPandas().
    """

    from pyspark.sql import functions as F

    # 1. Configurar la zona horaria de la sesión Spark como UTC.
    # Guardamos la configuración anterior para restaurarla después.
    zona_anterior = df.sparkSession.conf.get(
        "spark.sql.session.timeZone",
        "UTC"
    )

    df.sparkSession.conf.set(
        "spark.sql.session.timeZone",
        "UTC"
    )

    try:

        # 2. Filtrar únicamente las observaciones de potencia.
        datos = df.filter(
            F.col("variable") == "power"
        )

        # 3. Convertir la fecha a timestamp.
        datos = datos.withColumn(
            "timestamp_utc",
            F.to_timestamp(F.col("timestamp_utc"))
        )

        # 4. Obtener el inicio de la hora UTC.
        datos = datos.withColumn(
            "hour",
            F.date_trunc("hour", F.col("timestamp_utc"))
        )

        # 5. Agrupar por máquina y hora.
        # avg calcula la potencia media de las observaciones.
        # count(*) cuenta todas las observaciones del grupo.
        resultado = (
            datos
            .groupBy("machine_id", "hour")
            .agg(
                F.avg("value").alias("mean_power"),
                F.count("*").alias("n")
            )
        )

        # 6. Formatear la hora con el formato solicitado.
        resultado = resultado.withColumn(
            "hour",
            F.date_format(
                F.col("hour"),
                "yyyy-MM-dd HH:mm:ss"
            )
        )

        # 7. Ordenar los resultados.
        resultado = resultado.orderBy(
            "machine_id",
            "hour"
        )

        # 8. Recoger únicamente el resultado agregado en pandas.
        resultado_pandas = resultado.toPandas()

        # 9. Asegurar el orden de las columnas.
        resultado_pandas = resultado_pandas[
            ["machine_id", "hour", "mean_power", "n"]
        ]

        # 10. Reiniciar el índice.
        resultado_pandas = resultado_pandas.reset_index(drop=True)

        return resultado_pandas

    finally:
        # Restaurar la zona horaria anterior de la sesión Spark.
        df.sparkSession.conf.set(
            "spark.sql.session.timeZone",
            zona_anterior
        )
